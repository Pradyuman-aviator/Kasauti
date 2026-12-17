import pytest

from demo.scenarios_local import n1_input
from kasauti.compare.contract import MISSING, Contract, FieldRule
from kasauti.configaccess import get_config
from kasauti.verify.engine import VerifyInput, verify


def test_n1_acceptance_counts_confirmed_approvals():
    result = verify(n1_input())
    assert result.verdict == "BLOCKED"
    assert any(
        r.get("from") == "DECLINE" and r.get("to") == "APPROVE" and (r["count"], r["of"]) == (37, 2000)
        for r in result.reasons
    )
    assert any(r.get("id") == "no-new-risky-approvals" and r["requests"] == 37 for r in result.reasons)


def _comparison(candidate_decisions, *, fields=None, crash_first=False):
    candidates = iter(candidate_decisions)
    calls = 0

    def handler(request, context):
        nonlocal calls
        calls += 1
        config = get_config("demo")
        is_candidate = config["candidate"]
        if is_candidate and crash_first and calls == 3:
            raise RuntimeError("transient")
        decision = next(candidates) if is_candidate else "DECLINE"
        return {"statusCode": 200, "body": {"decision": decision, "nonce": calls}}

    contract = Contract.from_dict({
        "profile": "demo",
        "consumer": "demo",
        "fields": fields if fields is not None else {
            "$.decision": {"critical": True},
            "$.nonce": {"comparator": "ignore"},
        },
        "invariants": [{"id": "must-decline", "rule": "decision == DECLINE"}],
    })
    result = verify(VerifyInput(handler, "demo", {"candidate": False}, {"candidate": True}, [{}], contract))
    return result, calls


def test_stable_critical_transition_blocks_even_with_unstable_ignored_fields():
    result, calls = _comparison(["APPROVE"] * 3)
    assert calls == 5
    assert result.verdict == "BLOCKED"
    assert result.uncertainty == []


def test_unconfirmed_critical_transition_is_inconclusive():
    result, calls = _comparison(["APPROVE", "DECLINE", "APPROVE"])
    assert calls == 5
    assert result.verdict == "INCONCLUSIVE"
    assert not result.failing_ids


def test_invariants_get_confirmed_without_any_configured_field_comparators():
    result, calls = _comparison(["APPROVE"] * 3, fields={})
    assert calls == 5
    assert result.verdict == "BLOCKED"
    assert result.reasons[0]["id"] == "must-decline"


def test_transient_candidate_crash_is_inconclusive():
    result, _ = _comparison(["DECLINE", "DECLINE"], crash_first=True)
    assert result.verdict == "INCONCLUSIVE"


def test_exact_comparator_records_structured_critical_transitions():
    def handler(request, context):
        return {"body": {"limits": get_config("demo")}}

    contract = Contract.from_dict({
        "profile": "demo",
        "consumer": "demo",
        "fields": {"$.limits": {"critical": True}},
    })
    result = verify(VerifyInput(handler, "demo", {"a": [1]}, {"a": [2]}, [{}], contract))
    assert result.verdict == "BLOCKED"
    assert result.reasons[0]["from"] == {"a": [1]}
    assert result.reasons[0]["to"] == {"a": [2]}


@pytest.mark.parametrize(
    ("comparator", "old", "new", "expected"),
    [
        ("set", MISSING, [], "changed"),
        ("set", [1, 1, 2], [2, 1], "same"),
        ("count", 1, 2, "changed"),
        ("count", MISSING, [], "changed"),
        ("numeric", 100_000_000, 100_000_000.01, "changed"),
        ("numeric", True, 1, "changed"),
    ],
)
def test_comparison_edge_cases(comparator, old, new, expected):
    assert FieldRule("$.value", comparator).compare(old, new) == expected
