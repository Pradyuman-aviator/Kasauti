from kasauti.compare.contract import MISSING, Contract, FieldRule
from kasauti.configaccess import get_config
from kasauti.verify.engine import VerifyInput, verify
from kasauti.verify.versions import verify_code_versions


def test_budget_comparator_allows_growth_up_to_ratio():
    rule = FieldRule("$.cost", comparator="budget", max_ratio=2.0, abs_tol=1)
    assert rule.compare(10, 5) == "same"          # cheaper is fine
    assert rule.compare(10, 21) == "same"         # 2 x 10 + 1
    assert rule.compare(10, 22) == "changed"
    assert rule.compare(10, MISSING) == "changed"
    assert rule.compare("a", "a") == "same"


def test_budget_comparator_loads_from_contract_yaml_shape():
    c = Contract.from_dict({"profile": "p", "consumer": "c",
                            "fields": {"$.steps": {"comparator": "budget", "max_ratio": 3.0}}})
    assert c.fields[0].max_ratio == 3.0 and c.fields[0].compare(100, 301) == "changed"


def _v1(event, context=None):
    return {"statusCode": 200, "body": {"value": get_config("p")["a"]}}


def _v2(event, context=None):
    cfg = get_config("p")
    return {"statusCode": 200, "body": {"value": cfg["a"] + cfg["extra"]["n"]}}   # crashes on a blank row


def _inp():
    contract = Contract.from_dict({"profile": "p", "consumer": "c",
                                   "fields": {"$.value": {"comparator": "exact", "critical": True}}})
    return VerifyInput(handler=_v1, profile="p", baseline={"a": 1, "extra": {"n": 1}},
                       candidate={"a": 1, "extra": {"n": None}}, corpus=[{"id": i} for i in range(20)],
                       contract=contract)


def test_matrix_keeps_worst_verdict_and_tags_reasons():
    res = verify_code_versions(_inp(), {"v1": _v1, "v2": _v2})
    # v1 never reads extra.n, so replay cannot vouch for it: review; v2 reads it and crashes.
    assert res.verdicts == {"v1": "REVIEW_REQUIRED", "v2": "BLOCKED"}
    assert res.verdict == "BLOCKED" and res.blocking
    assert {r["code_version"] for r in res.reasons if r["effect"] == "BLOCKED"} == {"v2"}
    assert any(r["kind"] == "crash" for r in res.reasons)
    assert res.record["differs_by_code_version"] is True


def test_matrix_single_version_matches_plain_verify():
    assert verify_code_versions(_inp(), {"v1": _v1}).verdict == verify(_inp()).verdict == "REVIEW_REQUIRED"


def test_matrix_requires_a_version():
    import pytest
    with pytest.raises(ValueError):
        verify_code_versions(_inp(), {})
