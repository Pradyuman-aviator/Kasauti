"""N1, the flagship (design doc §7.4): each edit alone behaves differently from both together."""

import dataclasses

import pytest

from demo.chillar_pay import data
from demo.scenarios_local import n1_input
from kasauti.diff.units import apply_units, diff
from kasauti.repair.search import repair
from kasauti.verify.engine import verify


@pytest.fixture(scope="module")
def inp():
    return n1_input(n=600)


def _with(inp, *paths):
    units = [u for u in diff(inp.baseline, inp.candidate) if u.id in paths or not u.id.startswith("device_rules")]
    return dataclasses.replace(inp, candidate=apply_units(inp.baseline, units))


def test_v43_changes_154_paths(inp):
    assert len(diff(inp.baseline, inp.candidate)) == 154


def test_both_edits_blocked_by_invariant(inp):
    res = verify(inp)
    assert res.verdict == "BLOCKED"
    assert any(r["kind"] == "contract" and r["id"] == "no-new-risky-approvals" for r in res.reasons)


def test_velocity_edit_alone_needs_review(inp):
    # Undeclared, and IA-12 covers only category risk settings: a human must look, even under 5%.
    res = verify(_with(inp, "device_rules.new_device.velocity_limit_per_hour"))
    assert res.verdict == "REVIEW_REQUIRED"
    assert any("only for edits to" in (r.get("why") or "") for r in res.reasons)


def test_fallback_edit_alone_needs_review(inp):
    assert verify(_with(inp, "device_rules.new_device.fallback")).verdict == "REVIEW_REQUIRED"


def test_category_refresh_alone_passes(inp):
    assert verify(_with(inp)).verdict == "PASS"


def test_unverified_kyc_is_declined_before_device_rules():
    from demo.chillar_pay.score_payment import decide
    rf = data.risk_features_v43()
    req = {"merchant_category": "5411", "amount": 500.0, "kyc_status": "PENDING",
           "device": {"is_new": True, "txn_count": 0}, "velocity_1h": 2}
    assert decide(req, rf)["decision"] == "DECLINE"


def test_repair_offers_152_pass_then_two_153_for_review(inp):
    rep = repair(inp)
    assert rep.conflicts == [["device_rules.new_device.fallback", "device_rules.new_device.velocity_limit_per_hour"]]
    assert [(o.revert, o.kept, o.verdict) for o in rep.options] == [
        (["device_rules.new_device.fallback", "device_rules.new_device.velocity_limit_per_hour"], 152, "PASS"),
        (["device_rules.new_device.fallback"], 153, "REVIEW_REQUIRED"),
        (["device_rules.new_device.velocity_limit_per_hour"], 153, "REVIEW_REQUIRED"),
    ]
