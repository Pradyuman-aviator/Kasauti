import pytest

from kasauti.compare.expr import ExprError, evaluate
from kasauti.diff.units import apply_units, diff


def test_implies_and_bare_constants():
    rule = "decision == APPROVE implies kyc_status == VERIFIED"
    assert evaluate(rule, {"decision": "APPROVE", "kyc_status": "VERIFIED"})
    assert not evaluate(rule, {"decision": "APPROVE", "kyc_status": "PENDING"})
    assert evaluate(rule, {"decision": "DECLINE", "kyc_status": "PENDING"})


def test_dotted_names_and_or_value():
    ctx = {"config": {"limit": 0}, "device": {"is_new": True}}
    assert evaluate("config.limit or 6", ctx) == 6
    assert evaluate("device.is_new", ctx) is True


def test_rejects_calls_and_attributes_outside_whitelist():
    with pytest.raises(ExprError):
        evaluate("__import__('os')", {})
    with pytest.raises(ExprError):
        evaluate("(lambda: 1)()", {})


def test_diff_units_and_apply_roundtrip():
    old = {"a": {"x": 1, "y": 2}, "b": {"keep": True}}
    new = {"a": {"x": 1, "y": 3}, "c": {"k": 1, "v": 2}}
    units = diff(old, new)
    assert sorted(u.id for u in units) == ["a.y", "b", "c"]
    assert apply_units(old, units) == new
    assert apply_units(old, []) == old
    only_y = [u for u in units if u.id == "a.y"]
    assert apply_units(old, only_y)["a"]["y"] == 3
