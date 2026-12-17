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
