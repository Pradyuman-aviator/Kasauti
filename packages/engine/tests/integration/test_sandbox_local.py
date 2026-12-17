import os
import socket
import sys
import time

import pytest

from demo.chillar_pay import data, score_payment
from kasauti.capture import runtime
from kasauti.capture.capsule import capture_synthetic
from kasauti.capture.tape import TapeMiss
from kasauti.sandbox.local import SandboxChildError, SandboxOutputLimit, SandboxTimeout, replay_one
from kasauti.verify.local_replay import run_one, snapshot

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="local fork replay uses Linux process limits")


def test_forked_replay_matches_demo_behaviour_and_config_reads():
    request = data.traffic(1)[0]
    config = snapshot("risk-features", data.risk_features_v42(), 42)
    assert replay_one(score_payment.handler, request, config) == run_one(score_payment.handler, request, config)


def test_forked_replay_consumes_captured_runtime_tape(monkeypatch):
    monkeypatch.setattr(runtime, "time", lambda: 123.0)

    def handler(event, context):
        return {"body": {"timestamp": runtime.clock_time()}}

    capture = capture_synthetic(handler, [("demo", {})], {}, limits={"demo": 1}, key=bytes(32))
    capsule, = capture.capsules
    assert replay_one(handler, capsule.request, {}, tape=capsule.tape) == capsule.recorded
    with pytest.raises(TapeMiss, match="dependency"):
        replay_one(handler, capsule.request, {})


def test_requests_do_not_share_process_mutations():
    seen = []

    def handler(event, context):
        seen.append(event["id"])
        return {"statusCode": 200, "body": {"pid": os.getpid(), "seen": seen}}

    first = replay_one(handler, {"id": "first"}, {}).body
    second = replay_one(handler, {"id": "second"}, {}).body
    assert first["pid"] != os.getpid()
    assert second["pid"] != os.getpid()
    assert first["seen"] == ["first"]
    assert second["seen"] == ["second"]
    assert seen == []


@pytest.mark.parametrize("operation", [socket.socket, lambda: socket.getaddrinfo("localhost", 443)])
def test_python_network_calls_fail_as_tape_misses(operation):
    def handler(event, context):
        operation()
        return {}

    with pytest.raises(TapeMiss, match="dependency"):
        replay_one(handler, {}, {})


def test_deadline_terminates_child_and_parent_can_replay_again():
    def stall(event, context):
        time.sleep(30)

    with pytest.raises(SandboxTimeout):
        replay_one(stall, {}, {}, timeout=0.1)
    assert replay_one(lambda event, context: {"statusCode": 200}, {}, {}).status == 200


def test_output_limit_aborts_oversized_result():
    def handler(event, context):
        return {"body": {"large": "x" * 1024}}

    with pytest.raises(SandboxOutputLimit):
        replay_one(handler, {}, {}, output_bytes=128)


def test_memory_limit_rejects_large_allocation():
    def handler(event, context):
        return {"body": {"large": bytearray(1024 * 1024 * 1024)}}

    assert replay_one(handler, {}, {}).exception == "MemoryError: handler"


def test_abrupt_child_exit_has_no_result():
    def handler(event, context):
        os._exit(3)

    with pytest.raises(SandboxChildError, match="exited without a result"):
        replay_one(handler, {}, {})


@pytest.mark.parametrize("limits", [{"timeout": 0}, {"timeout": float("nan")}, {"output_bytes": -1}])
def test_invalid_limits_raise_before_forking(limits):
    with pytest.raises(ValueError, match="positive and finite"):
        replay_one(score_payment.handler, {}, {}, **limits)
