from uuid import UUID

import pytest

from demo.chillar_pay import data, price_quote
from kasauti.capture import runtime
from kasauti.capture.capsule import capture_initialization, capture_synthetic, replay_initialization
from kasauti.capture.tape import TapeMiss, TapeRecorder
from kasauti.verify.local_replay import snapshot

KEY = bytes(range(32))


def test_synthetic_capture_replays_sanitized_request_and_reports_sampling():
    first, second = data.traffic(2)
    first = {**first, "customer_mobile": "+919812345678"}
    config = snapshot("pricing", data.pricing_v1(), 1)
    result = capture_synthetic(
        price_quote.handler,
        [("sampled", first), ("sampled", second), ("excluded", second)],
        config,
        limits={"sampled": 1},
        key=KEY,
    )

    assert result.seen_by_stratum == {"sampled": 2, "excluded": 1}
    assert result.captured_by_stratum == {"sampled": 1, "excluded": 0}
    capsule, = result.capsules
    assert capsule.stratum == "sampled"
    assert capsule.request["payment_id"] == first["payment_id"]          # business IDs are kept (#46 policy)
    assert capsule.request["customer_mobile"] != first["customer_mobile"]  # personal data is pseudonymized
    assert capsule.request["customer_mobile"].startswith("+91") and len(capsule.request["customer_mobile"]) == 13
    assert result.dropped_by_scanner == 0
    assert capsule.recorded.body["quote_id"] == f"q_{capsule.request['payment_id']}"
    assert capsule.recorded.config_reads[0]["version"] == 1
    assert capsule.replay(price_quote.handler, config) == capsule.recorded


def test_synthetic_capture_rejects_negative_limit():
    with pytest.raises(ValueError, match="nonnegative"):
        capture_synthetic(price_quote.handler, [], {}, limits={"demo": -1}, key=KEY)


def test_capsule_replays_runtime_values_without_calling_providers(monkeypatch):
    identifier = UUID("d3bc9692-feac-4adc-a2be-28ae6fd50964")
    monkeypatch.setattr(runtime, "time", lambda: 123.0)
    monkeypatch.setattr(runtime, "random", lambda: 0.25)
    monkeypatch.setattr(runtime, "uuid4", lambda: identifier)

    def handler(event, context):
        return {"statusCode": 200, "body": {
            "time": runtime.clock_time(),
            "random": runtime.random_float(),
            "uuid": str(runtime.new_uuid()),
        }}

    result = capture_synthetic(handler, [("demo", {})], {}, limits={"demo": 1}, key=KEY)
    capsule, = result.capsules
    assert capsule.recorded.body == {"time": 123.0, "random": 0.25, "uuid": str(identifier)}

    def unexpected_provider():
        raise AssertionError("Replay accessed a live provider")

    monkeypatch.setattr(runtime, "time", unexpected_provider)
    monkeypatch.setattr(runtime, "random", unexpected_provider)
    monkeypatch.setattr(runtime, "uuid4", unexpected_provider)
    assert capsule.replay(handler, {}) == capsule.recorded

    with pytest.raises(TapeMiss, match="did not match"):
        capsule.replay(lambda event, context: {"body": {"random": runtime.random_float()}}, {})
    with pytest.raises(TapeMiss, match="unconsumed calls"):
        capsule.replay(lambda event, context: {"body": {}}, {})


def test_runtime_scope_restores_provider_after_failed_capture(monkeypatch):
    monkeypatch.setattr(runtime, "random", lambda: 0.5)
    outer = TapeRecorder()
    inner = TapeRecorder()
    with runtime.runtime_tape(outer):
        with pytest.raises(ValueError, match="test failure"), runtime.runtime_tape(inner):
            runtime.random_float()
            raise ValueError("test failure")
        assert runtime.random_float() == 0.5
    assert runtime.random_float() == 0.5
    assert len(inner.entries) == len(outer.entries) == 1


def test_capsule_with_a_leaked_secret_is_dropped_not_stored():
    leaked = {**data.traffic(1)[0], "note": "AKIAIOSFODNN7EXAMPLE"}
    config = snapshot("pricing", data.pricing_v1(), 1)
    result = capture_synthetic(price_quote.handler, [("s", leaked)], config, limits={"s": 1}, key=KEY)
    assert result.capsules == [] and result.dropped_by_scanner == 1


@pytest.mark.parametrize("channel", ["behaviour", "dependency"])
def test_capsule_scanner_checks_result_and_dependency_tape(channel):
    def handler(event, context):
        canary = "AKIAIOSFODNN7EXAMPLE"
        if channel == "behaviour":
            return {"body": {"credential": canary}}
        runtime.dependency_call("fake.service", {"resource": "test"}, lambda: canary)
        return {"body": {}}

    result = capture_synthetic(handler, [("s", {})], {}, limits={"s": 1}, key=KEY)
    assert result.dropped_by_scanner == 1
    assert result.captured_by_stratum["s"] == 0
    assert result.capsules == []


def test_initialization_replays_separately_from_request_inputs(monkeypatch):
    monkeypatch.setattr(runtime, "time", lambda: 123.0)

    def initializer():
        startup = runtime.clock_time()
        return lambda event, context: {"body": {"started_at": startup, "handled_at": runtime.clock_time()}}

    handler, init_tape = capture_initialization(initializer)
    monkeypatch.setattr(runtime, "time", lambda: 124.0)
    result = capture_synthetic(handler, [("s", {})], {}, limits={"s": 1}, key=KEY)
    capsule, = result.capsules
    monkeypatch.setattr(runtime, "time", lambda: pytest.fail("replay used the live clock"))
    restored = replay_initialization(initializer, init_tape)
    assert capsule.replay(restored, {}).body == {"started_at": 123.0, "handled_at": 124.0}
    assert len(init_tape) == len(capsule.tape) == 1
    with pytest.raises(TapeMiss, match="unconsumed"):
        replay_initialization(lambda: handler, init_tape)


def test_initialization_rejects_secrets_without_returning_tape():
    def initializer():
        runtime.dependency_call("fake.service", {}, lambda: "AKIAIOSFODNN7EXAMPLE")
        return price_quote.handler

    with pytest.raises(ValueError, match="rejected by the capture scanner") as error:
        capture_initialization(initializer)
    assert "AKIA" not in str(error.value)
