import json
import sys
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml

from demo.chillar_pay import data
from kasauti.aws import replay
from kasauti.verify.local_replay import snapshot


def _score_job():
    return {
        "handler": "score_payment",
        "request": data.traffic(1)[0],
        "snapshot": snapshot("risk-features", data.risk_features_v42(), 42),
    }


@pytest.mark.skipif(sys.platform != "linux", reason="fork replay requires Linux")
def test_sandbox_batch_preserves_job_order_and_reports_individual_failures():
    job = _score_job()
    unused_tape = [{"operation": "time.time", "arguments": "[]", "result": "10.0"}]
    event = {"source": "SIMULATED", "jobs": [job, {**job, "handler": "unknown"}, {**job, "tape": unused_tape}]}
    result = replay.sandbox_batch_handler(event)
    assert [item["status"] for item in result["results"]] == ["REPLAYED", "INVALID", "TAPE_MISS"]
    assert result["results"][0]["behaviour"]["config_reads"][0]["version"] == 42


def test_runner_invokes_named_sandbox_and_closes_response(monkeypatch):
    event = {"source": "SIMULATED", "jobs": [_score_job()]}
    result = {"source": "SIMULATED", "results": [{"status": "REPLAYED"}]}
    payload = BytesIO(json.dumps(result).encode())
    client = Mock()
    client.invoke.return_value = {"Payload": payload, "StatusCode": 200}
    monkeypatch.setenv("KASAUTI_SANDBOX_FUNCTION", "test-sandbox")
    assert replay.runner_handler(event, lambda_client=client) == result
    request = client.invoke.call_args.kwargs
    assert request["FunctionName"] == "test-sandbox"
    assert request["InvocationType"] == "RequestResponse"
    assert json.loads(request["Payload"]) == event
    assert payload.closed


@pytest.mark.parametrize("response,status", [
    ({"StatusCode": 200, "FunctionError": "Unhandled"}, "invocation failed"),
    ({"StatusCode": 200, "message": "bad response"}, "invalid batch result"),
])
def test_runner_handles_sandbox_errors_without_returning_raw_payload(monkeypatch, response, status):
    client = Mock()
    client.invoke.return_value = {**response, "Payload": BytesIO(b'{"details":"synthetic token"}')}
    monkeypatch.setenv("KASAUTI_SANDBOX_FUNCTION", "test-sandbox")
    with pytest.raises(RuntimeError, match=status) as error:
        replay.runner_handler({"source": "SIMULATED", "jobs": [{}]}, lambda_client=client)
    assert "synthetic token" not in str(error.value)


def test_runner_rejects_invalid_batches_before_invoking(monkeypatch):
    client = Mock()
    monkeypatch.setattr(replay, "MAX_REQUEST_BYTES", 10)
    with pytest.raises(ValueError, match="payload limit"):
        replay.runner_handler({"source": "SIMULATED", "jobs": [{}]}, lambda_client=client)
    with pytest.raises(ValueError, match="Expected a SIMULATED batch"):
        replay.runner_handler({"source": "PRODUCTION", "jobs": [{}]}, lambda_client=client)
    client.invoke.assert_not_called()


def test_optional_infrastructure_has_separate_runner_and_no_external_sandbox_routes():
    root = Path(__file__).resolve().parents[2]
    resources = yaml.load((root / "infra/template.yaml").read_text(), Loader=yaml.BaseLoader)["Resources"]
    vpc = resources["ReplayVpc"]["Properties"]
    assert vpc["EnableDnsSupport"] == vpc["EnableDnsHostnames"] == "false"
    assert resources["ReplaySubnet"]["Properties"]["MapPublicIpOnLaunch"] == "false"
    assert resources["ReplaySecurityGroup"]["Properties"]["SecurityGroupEgress"] == [
        {"IpProtocol": "-1", "CidrIp": "127.0.0.1/32"}
    ]
    assert not any(resource["Type"] in {"AWS::EC2::Route", "AWS::EC2::VPCEndpoint", "AWS::EC2::VPCGatewayAttachment"}
                   for resource in resources.values())
    sandbox = resources["ReplaySandboxFunction"]["Properties"]
    assert sandbox["Role"] == "ReplaySandboxRole.Arn"
    assert sandbox["VpcConfig"]["SubnetIds"] == ["ReplaySubnet"]
    runner = resources["ReplayRunnerFunction"]["Properties"]
    assert "VpcConfig" not in runner
    assert runner["Policies"] == [{"LambdaInvokePolicy": {"FunctionName": "ReplaySandboxFunction"}}]
