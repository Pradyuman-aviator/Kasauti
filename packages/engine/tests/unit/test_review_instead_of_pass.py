"""Harmful changes replay cannot see go to a human instead of passing (found by the held-out run, #32)."""

import copy
from pathlib import Path

from demo.chillar_pay import data, price_quote, score_payment
from kasauti.compare.contract import Contract
from kasauti.verify.engine import VerifyInput, verify
from kasauti.verify.reads import changed_existing, read_paths

CONTRACTS = Path(__file__).resolve().parents[2] / "demo" / "chillar_pay" / "contracts"


def _risk(cand, n=300):
    return VerifyInput(handler=score_payment.handler, profile="risk-features", baseline=data.risk_features_v42(),
                       candidate=cand, corpus=data.traffic(n), contract=Contract.load(CONTRACTS / "risk-features.yaml"),
                       request_class=data.request_class)


def _pricing(cand, n=300):
    return VerifyInput(handler=price_quote.handler, profile="pricing", baseline=data.pricing_v1(),
                       candidate=cand, corpus=data.traffic(n), contract=Contract.load(CONTRACTS / "pricing.yaml"),
                       request_class=data.request_class)


def test_unread_default_rate_change_goes_to_a_human():
    cand = copy.deepcopy(data.pricing_v1())
    cand["default"]["mdr_rate"] = 0.0          # every recorded payment has its own category rate
    res = verify(_pricing(cand))
    assert res.verdict == "REVIEW_REQUIRED"
    assert [(r["id"], r["paths"]) for r in res.reasons] == [("unexercised-change", ["default.mdr_rate"])]


def test_deleting_an_unread_setting_goes_to_a_human():
    cand = copy.deepcopy(data.pricing_v1())
    del cand["default"]["mdr_rate"]
    assert verify(_pricing(cand)).verdict == "REVIEW_REQUIRED"


def test_new_unread_key_is_cosmetic_and_passes():
    cand = copy.deepcopy(data.pricing_v1())
    cand["default"]["notes"] = "Q4 schedule"
    assert verify(_pricing(cand)).verdict == "PASS"


def test_velocity_zero_is_outside_the_standing_permission():
    cand = copy.deepcopy(data.risk_features_v42())
    cand["device_rules"]["new_device"]["velocity_limit_per_hour"] = 0
    res = verify(_risk(cand, 2000))
    assert res.verdict == "REVIEW_REQUIRED"
    assert any(r["kind"] == "behaviour" and "only for edits to" in r["why"] and
               "device_rules.new_device.velocity_limit_per_hour" in r["why"] for r in res.reasons)


def test_refresh_inside_the_permission_scope_is_not_sent_for_unread_categories():
    cand = copy.deepcopy(data.risk_features_v42())
    for cat in cand["categories"].values():   # some categories have no recorded traffic at small n
        cat["base_risk"] = round(cat["base_risk"] * 1.001, 6)
    res = verify(_risk(cand, 50))
    assert not any(r.get("id") == "unexercised-change" for r in res.reasons)


def test_read_paths_record_what_the_service_touched():
    cfg = data.pricing_v1()
    reads = read_paths(price_quote.handler, "pricing", [cfg], data.traffic(20))
    mcc = data.traffic(20)[0]["merchant_category"]
    assert reads.exercised(f"categories.{mcc}.mdr_rate")
    assert not reads.exercised("default.mdr_rate")


def test_changed_existing_ignores_added_keys_and_int_float_equality():
    base = [("a", 6), ("b", 1), ("c", "x")]
    cand = [("a", 6.0), ("b", 2), ("d", 1)]
    assert changed_existing(base, cand) == ["b", "c"]
