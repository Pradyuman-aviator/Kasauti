"""Static checks the verify engine runs before or beside replay (found by bench.stress10k)."""

from kasauti.compare.contract import Contract
from kasauti.verify.engine import MAX_CONFIG_DEPTH, VerifyInput, verify


def _handler(event, context=None):
    return {"statusCode": 200, "body": {"ok": True}}


def _inp(baseline, candidate):
    contract = Contract.from_dict({"profile": "p", "consumer": "c",
                                   "fields": {"$.ok": {"comparator": "exact", "critical": True}}})
    return VerifyInput(handler=_handler, profile="p", baseline=baseline, candidate=candidate,
                       corpus=[{"id": i} for i in range(5)], contract=contract, probe_neighbourhood=False)


def _static(res):
    return [(r["id"], r.get("path")) for r in res.reasons if r["kind"] == "static"]


def test_very_deep_config_is_blocked_without_recursing():
    nest = 1
    for _ in range(5000):  # far past Python's recursion limit
        nest = {"x": nest}
    res = verify(_inp({"b": 1}, {"b": 1, "a": nest}))
    assert res.verdict == "BLOCKED"
    assert res.reasons[0]["id"] == "config-too-deep" and res.reasons[0]["depth"] > MAX_CONFIG_DEPTH


def test_depth_at_the_limit_is_still_replayed():
    nest = 1
    for _ in range(MAX_CONFIG_DEPTH - 1):
        nest = {"x": nest}
    assert verify(_inp({"b": 1}, {"b": 1, "a": nest})).verdict == "PASS"


def test_number_to_string_is_blocked_even_when_no_request_reads_it():
    res = verify(_inp({"t": {"ttl": 300}}, {"t": {"ttl": "300"}}))
    assert res.verdict == "BLOCKED" and _static(res) == [("type-changed", "t.ttl")]


def test_number_to_bool_list_or_object_is_blocked():
    for new in (True, [300], {"v": 300}):
        assert _static(verify(_inp({"ttl": 300}, {"ttl": new}))) == [("type-changed", "ttl")]


def test_int_float_null_and_removal_are_left_to_replay():
    for cand in ({"ttl": 300.5}, {"ttl": None}, {}):
        res = verify(_inp({"ttl": 300}, cand))
        # not a static block; the handler never reads ttl, so replay hands it to a human
        assert _static(res) == [] and res.verdict == "REVIEW_REQUIRED"
        assert [r["id"] for r in res.reasons] == ["unexercised-change"]


def test_non_finite_paths_are_reported_without_recursion():
    res = verify(_inp({"a": [1.0, {"b": 2.0}]}, {"a": [float("nan"), {"b": float("inf")}]}))
    assert sorted(p for i, p in _static(res) if i == "non-finite-number") == ["a.0", "a.1.b"]
