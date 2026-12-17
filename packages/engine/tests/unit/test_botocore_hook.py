"""AWS SDK calls are recorded to the tape and replayed without the network (#5)."""

from __future__ import annotations

import datetime as dt
import io

import pytest

pytest.importorskip("botocore")

import botocore.session  # noqa: E402
from botocore.config import Config  # noqa: E402
from botocore.exceptions import ClientError  # noqa: E402
from botocore.exceptions import ConnectionError as TransportError  # noqa: E402
from botocore.response import StreamingBody  # noqa: E402
from botocore.stub import Stubber  # noqa: E402

from kasauti.capture import botocore_hook  # noqa: E402
from kasauti.capture.runtime import runtime_tape  # noqa: E402
from kasauti.capture.tape import RecordedCallError, TapeMiss, TapeRecorder, TapeReplay  # noqa: E402

# Port 9 (discard) on loopback: any real request fails, so a replay that
# reached the network would raise a transport error instead of passing.
DEAD = "http://127.0.0.1:9"


@pytest.fixture(autouse=True)
def hooks():
    botocore_hook.install()
    yield
    botocore_hook.uninstall()


def client(service: str):
    return botocore.session.get_session().create_client(
        service, region_name="ap-south-1", endpoint_url=DEAD,
        aws_access_key_id="testing", aws_secret_access_key="testing",
        config=Config(retries={"max_attempts": 1}, connect_timeout=1, read_timeout=1),
    )


def record_dynamo() -> TapeRecorder:
    ddb = client("dynamodb")
    stub = Stubber(ddb)
    stub.add_response("get_item", {"Item": {"pk": {"S": "u1"}, "limit": {"N": "500"}}}, {"TableName": "t", "Key": {"pk": {"S": "u1"}}})
    stub.add_client_error("get_item", "ProvisionedThroughputExceededException", "slow down", 400,
                          expected_params={"TableName": "t", "Key": {"pk": {"S": "u2"}}})
    tape = TapeRecorder()
    with stub, runtime_tape(tape):
        assert ddb.get_item(TableName="t", Key={"pk": {"S": "u1"}})["Item"]["limit"] == {"N": "500"}
        with pytest.raises(ClientError):
            ddb.get_item(TableName="t", Key={"pk": {"S": "u2"}})
    return tape


def test_records_success_and_aws_error():
    tape = record_dynamo()
    ops = [(e.operation, e.error_type) for e in tape.entries]
    assert ops == [("aws.dynamodb.GetItem", None), ("aws.dynamodb.GetItem", None)]
    assert '"status":400' in tape.entries[1].result


def test_replay_answers_without_network_and_reraises_same_error():
    tape = record_dynamo()
    ddb = client("dynamodb")  # no stubber: only the tape can answer
    replay = TapeReplay(tape.entries)
    with runtime_tape(replay):
        item = ddb.get_item(TableName="t", Key={"pk": {"S": "u1"}})["Item"]
        with pytest.raises(ddb.exceptions.ProvisionedThroughputExceededException) as err:
            ddb.get_item(TableName="t", Key={"pk": {"S": "u2"}})
    assert item == {"pk": {"S": "u1"}, "limit": {"N": "500"}}
    assert err.value.response["Error"]["Code"] == "ProvisionedThroughputExceededException"
    replay.assert_consumed()


def test_replay_with_different_arguments_is_a_tape_miss():
    tape = record_dynamo()
    with runtime_tape(TapeReplay(tape.entries)), pytest.raises(TapeMiss):
        client("dynamodb").get_item(TableName="t", Key={"pk": {"S": "someone-else"}})


def test_unrecorded_call_never_reaches_the_network():
    with runtime_tape(TapeReplay([])), pytest.raises(TapeMiss):
        client("sqs").list_queues()


def test_transport_error_is_recorded_and_replayed_by_type():
    tape = TapeRecorder()
    with runtime_tape(tape), pytest.raises(TransportError):
        client("sqs").list_queues()
    assert tape.entries[0].operation == "aws.sqs.ListQueues"
    assert tape.entries[0].error_type.startswith("botocore.exceptions.")
    with runtime_tape(TapeReplay(tape.entries)), pytest.raises(RecordedCallError):
        client("sqs").list_queues()


def test_streaming_body_and_datetime_round_trip():
    s3 = client("s3")
    stub = Stubber(s3)
    when = dt.datetime(2026, 12, 17, 9, 30, tzinfo=dt.timezone.utc)
    stub.add_response("get_object", {"Body": StreamingBody(io.BytesIO(b"limit=500"), 9), "LastModified": when},
                      {"Bucket": "b", "Key": "cfg"})
    tape = TapeRecorder()
    with stub, runtime_tape(tape):
        assert s3.get_object(Bucket="b", Key="cfg")["Body"].read() == b"limit=500"  # caller still gets the bytes
    with runtime_tape(TapeReplay(tape.entries)):
        out = client("s3").get_object(Bucket="b", Key="cfg")
    assert out["Body"].read() == b"limit=500"
    assert out["LastModified"] == when


def test_without_a_tape_hooks_stay_out_of_the_way():
    ddb = client("dynamodb")
    with Stubber(ddb) as stub:
        stub.add_response("list_tables", {"TableNames": ["limits"]}, {})
        assert ddb.list_tables()["TableNames"] == ["limits"]


def test_captured_capsule_replays_a_boto3_handler_offline():
    from kasauti.capture.capsule import capture_synthetic

    ddb = client("dynamodb")
    stub = Stubber(ddb)
    stub.add_response("get_item", {"Item": {"limit": {"N": "500"}}}, {"TableName": "limits", "Key": {"pk": {"S": "m1"}}})

    def handler(event, context):
        item = ddb.get_item(TableName="limits", Key={"pk": {"S": event["merchant"]}})["Item"]
        return {"statusCode": 200, "body": {"approve": event["amount"] <= int(item["limit"]["N"])}}

    with stub:
        capture = capture_synthetic(handler, [("card", {"merchant": "m1", "amount": 120})], {},
                                    limits={"card": 1}, key=bytes(32))
    capsule, = capture.capsules
    assert [e.operation for e in capsule.tape] == ["aws.dynamodb.GetItem"]
    # The stubber is gone and the endpoint is dead: only the capsule's tape can answer.
    assert capsule.replay(handler, {}) == capsule.recorded
