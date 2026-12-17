import pytest

from kasauti import io
from kasauti.configaccess import get_config
from kasauti.faults.plan import FaultPlan
from kasauti.sequences.replay import verify_faults
from kasauti.sequences.store import Store


def test_plan_recovers_after_its_first_calls():
    plan = FaultPlan.from_dict({"id": "recover", "dependency": "model", "fault": "timeout", "calls": "first 2"})
    assert [plan.fault_for("model", n) for n in (1, 2, 3)] == ["timeout", "timeout", None]
    assert plan.fault_for("unrelated", 1) is None


def test_seeded_shares_are_reproducible_and_vary_by_request():
    plan = FaultPlan("half", "model", "throttling", share=0.5, seed=32)
    ids = list(map(str, range(20)))
    observed = [plan.fault_for("model", 1, request_id=i) for i in ids]
    assert observed == [plan.fault_for("model", 1, request_id=i) for i in ids]
    assert set(observed) == {"throttling", None}


@pytest.mark.parametrize("fault", ["partial_outage", "5xx"])
def test_unavailable_faults_fail_one_attempt_without_calling_dependency(fault):
    def live():
        pytest.fail("faulted attempt reached dependency")

    with io.io_context(io.IOContext(Store(), FaultPlan("fault", "model", fault))) as ctx:
        with pytest.raises(io.DependencyUnavailable):
            io.call("model", live)
    assert ctx.attempts["model"] == 1


def test_duplicate_delivery_and_stale_response():
    seen = []
    with io.io_context(io.IOContext(Store(), FaultPlan("double", "model", "duplicate"))) as duplicate:
        io.call("model", lambda: seen.append("delivery"))
    assert seen == ["delivery", "delivery"]
    assert duplicate.attempts["model"] == 1

    plan = FaultPlan("cached", "model", "stale", response={"values": [1]})
    with io.io_context(io.IOContext(Store(), plan)):
        reply = io.call("model", lambda: pytest.fail("stale response called dependency"))
        reply["values"].append(2)
        assert io.call("model", lambda: pytest.fail("stale response called dependency")) == {"values": [1]}


def test_attempts_are_counted_across_dependencies_and_worst_survives_later_requests():
    def handler(request, context):
        attempts = get_config("demo")["attempts"] if request["id"] == "heavy" else 1
        for _ in range(attempts):
            io.call("one", lambda: None)
            io.call("two", lambda: None)
        return {"body": {"decision": "QUEUE"}}

    res = verify_faults(
        handler, [{"id": "heavy"}, {"id": "light"}],
        {"demo": {"data": {"attempts": 1}}}, {"demo": {"data": {"attempts": 4}}},
        [FaultPlan("unused", "third", "timeout")],
        {"attempts_per_request_max": 6, "time_to_outcome_ms_max": 1,
         "on_dependency_failure": {"decision_in": ["QUEUE"]}},
    )
    assert res["verdict"] == "BLOCKED"
    assert res["worst"]["unused"]["candidate_attempts"] == 8
    assert res["reasons"][0]["requests"] == 1


def test_successful_retry_does_not_trigger_the_fail_safe_only_rule():
    def handler(request, context):
        for _ in range(get_config("demo")["attempts"]):
            try:
                io.call("model", lambda: None)
                return {"body": {"decision": "APPROVE"}}
            except io.DependencyThrottled:
                continue
        return {"body": {"decision": "QUEUE"}}

    result = verify_faults(
        handler, [{"id": "one"}],
        {"demo": {"data": {"attempts": 1}}}, {"demo": {"data": {"attempts": 2}}},
        [FaultPlan("recover", "model", "throttling", first_calls=1)],
        {"attempts_per_request_max": 6, "time_to_outcome_ms_max": 1,
         "on_dependency_failure": {"decision_in": ["QUEUE"]}},
    )
    assert result["verdict"] == "PASS"


@pytest.mark.parametrize("bad", [{"fault": "unknown"}, {"calls": "first"}, {"calls": "first 3", "share": 0.5}])
def test_invalid_fault_plans_fail_explicitly(bad):
    with pytest.raises(ValueError):
        FaultPlan.from_dict({"id": "fault", "dependency": "model", "fault": "5xx", **bad})
