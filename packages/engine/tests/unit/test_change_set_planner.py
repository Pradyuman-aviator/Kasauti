from kasauti.graph.planner import Dependency, ProfileVersion, check_snapshot, plan_change_set


def version(number, **data):
    return ProfileVersion(str(number), data)


def test_transition_waits_for_compatible_provider():
    edges = [Dependency("schema-required", "app", "store", "consumer.required <= provider.supports")]
    baseline = {"app": version(1, required=1), "store": version(1, supports=1)}
    changes = {"app": version(2, required=2), "store": version(2, supports=2)}
    result = plan_change_set(baseline, changes, edges)

    assert result.verdict == "PASS"
    assert result.order == ("store", "app")
    assert baseline["app"].version == "1"


def test_individually_valid_final_changes_can_require_an_atomic_rollout():
    edges = [Dependency("same-version", "app", "store", "consumer.schema == provider.schema")]
    baseline = {"app": version(1, schema=1), "store": version(1, schema=1)}
    changes = {"app": version(2, schema=2), "store": version(2, schema=2)}
    assert check_snapshot(baseline | changes, edges) == ()
    result = plan_change_set(baseline, changes, edges)
    assert result.verdict == "BLOCKED"
    assert {(fact.consumer_version, fact.provider_version) for fact in result.incompatibilities} == {
        ("1", "2"), ("2", "1"),
    }


def test_missing_or_unevaluable_dependency_is_fail_closed():
    edge = Dependency("schema-required", "app", "store", "consumer.required <= provider.supports")
    baseline = {"app": version(1, required=1)}
    missing = plan_change_set(baseline, {}, [edge])
    assert missing.verdict == "BLOCKED"
    assert missing.incompatibilities[0].reason == "missing profile snapshot"
    invalid = plan_change_set(baseline, {"store": version(1)}, [edge])
    assert invalid.verdict == "BLOCKED"
    assert invalid.incompatibilities[0].reason == "contract could not be evaluated"


def test_exhausted_search_is_inconclusive():
    result = plan_change_set({}, {"app": version(1)}, [], search_limit=1)
    assert result.verdict == "INCONCLUSIVE"


def test_check_order_refuses_the_first_incompatible_intermediate_snapshot():
    from kasauti.graph.planner import check_order
    edges = [Dependency("schema-required", "app", "store", "consumer.required <= provider.supports")]
    baseline = {"app": version(1, required=1), "store": version(1, supports=1)}
    changes = {"app": version(2, required=2), "store": version(2, supports=2)}
    bad = check_order(baseline, changes, ("app", "store"), edges)
    assert bad.verdict == "REFUSED" and bad.failed_step == 1
    assert dict(bad.snapshot) == {"app": "2", "store": "1"}
    assert check_order(baseline, changes, ("store", "app"), edges).verdict == "PASS"


def test_memory_blocks_known_combination_and_ignores_fail_closed_facts():
    from kasauti.graph.planner import IncompatibilityMemory, verify_snapshot
    edge = Dependency("schema-required", "app", "store", "consumer.required <= provider.supports")
    memory = IncompatibilityMemory()
    first = verify_snapshot({"app": version(2, required=2), "store": version(1, supports=1)}, [edge], memory, "run_1")
    assert first.verdict == "BLOCKED" and not first.known
    again = verify_snapshot({"app": version(2, required=2), "store": version(1, supports=1)}, [edge], memory, "run_2")
    assert again.known and again.evidence == ("run_1",)
    assert verify_snapshot({"app": version(2, required=2), "store": version(2, supports=2)}, [edge], memory,
                           "run_3").verdict == "PASS"
    verify_snapshot({"app": version(3, required=2), "store": version(3)}, [edge], memory, "run_4")
    assert len(memory.facts) == 1                       # "could not be evaluated" is not a fact


def test_missing_reports_references_absent_from_every_collection():
    from kasauti.compare.expr import evaluate
    ctx = {"c": {"a": 1, "b": 2, "z": 3}, "p": {"a": 0}, "alias": {"b": "a"}}
    assert evaluate("missing(c, p, alias)", ctx) == ["z"]
    assert evaluate("missing(c, p) == []", ctx) is False
