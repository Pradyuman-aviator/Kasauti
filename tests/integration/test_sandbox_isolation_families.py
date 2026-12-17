import os
import socket
import sys
from unittest.mock import Mock

import pytest

from kasauti.capture import runtime
from kasauti.capture.tape import TapeMiss, TapeRecorder
from kasauti.sandbox.iam import AWS_CREDENTIAL_ENV, verify_denied_permissions
from kasauti.sandbox.local import replay_one
from kasauti.verify.local_replay import run_one

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="local fork replay uses Linux process limits")


def test_network_isolation_detects_bypassed_dns_backstop(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_: [])

    def probe(event, context):
        socket.getaddrinfo("example.invalid", 443)
        return {"statusCode": 200}

    def check(run):
        try:
            run(probe, {}, {})
        except TapeMiss:
            return
        raise AssertionError("DNS lookup escaped the sandbox")

    check(replay_one)
    with pytest.raises(AssertionError, match="DNS lookup escaped"):
        check(run_one)


def test_iam_credential_environment_detects_unscrubbed_child(monkeypatch):
    for name in AWS_CREDENTIAL_ENV:
        monkeypatch.setenv(name, "synthetic-credential-marker")
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "false")

    def probe(event, context):
        return {"body": {
            "present": sorted(AWS_CREDENTIAL_ENV.intersection(os.environ)),
            "metadata_disabled": os.environ.get("AWS_EC2_METADATA_DISABLED"),
        }}

    def check(run):
        assert run(probe, {}, {}).body == {"present": [], "metadata_disabled": "true"}, "credential source present"

    check(replay_one)
    with pytest.raises(AssertionError, match="credential source present"):
        check(run_one)
    assert all(name in os.environ for name in AWS_CREDENTIAL_ENV)


def test_iam_policy_simulator_detects_broken_allow_policy():
    role = "arn:aws:iam::123456789012:role/sandbox"
    resource = "arn:aws:s3:::kasauti-demo/private"
    client = Mock()
    decision = {"EvalActionName": "s3:GetObject", "EvalResourceName": resource, "EvalDecision": "explicitDeny"}
    client.simulate_principal_policy.return_value = {"EvaluationResults": [decision]}
    pair = ("s3:GetObject", resource)
    assert verify_denied_permissions(client, role, [pair]) == {pair: "explicitDeny"}
    client.simulate_principal_policy.assert_called_once_with(
        PolicySourceArn=role, ActionNames=["s3:GetObject"], ResourceArns=[resource]
    )
    decision["EvalDecision"] = "allowed"
    with pytest.raises(RuntimeError, match="did not deny"):
        verify_denied_permissions(client, role, [pair])


@pytest.mark.parametrize("override", [{"IsTruncated": True}, {"EvaluationResults": []}])
def test_iam_policy_simulator_rejects_incomplete_evidence(override):
    client = Mock()
    client.simulate_principal_policy.return_value = {
        "EvaluationResults": [{"EvalActionName": "s3:ListAllMyBuckets", "EvalResourceName": "*",
                               "EvalDecision": "implicitDeny"}],
        **override,
    }
    with pytest.raises(RuntimeError, match="Incomplete IAM simulation"):
        verify_denied_permissions(client, "role", [("s3:ListAllMyBuckets", "*")])


def test_dependency_interception_detects_bypassed_tape(monkeypatch):
    monkeypatch.setattr(runtime, "time", lambda: 12.0)
    recorder = TapeRecorder()
    with runtime.runtime_tape(recorder):
        runtime.clock_time()
    monkeypatch.setattr(runtime, "time", lambda: 20.0)

    def probe(event, context):
        return {"body": {"timestamp": runtime.clock_time()}}

    def check(result):
        assert result.body == {"timestamp": 12.0}, "recorded clock value was bypassed"

    check(replay_one(probe, {}, {}, tape=recorder.entries))
    with pytest.raises(AssertionError, match="recorded clock value was bypassed"):
        check(run_one(probe, {}, {}))


def test_process_isolation_detects_reused_process_state():
    seen = []

    def probe(event, context):
        seen.append(event["id"])
        return {"body": {"seen": list(seen)}}

    def check(run):
        assert run(probe, {"id": "first"}, {}).body == {"seen": ["first"]}
        assert run(probe, {"id": "second"}, {}).body == {"seen": ["second"]}, "prior request state leaked"

    check(replay_one)
    with pytest.raises(AssertionError, match="prior request state leaked"):
        check(run_one)
