"""Regressions for holes the stress suite found (bench/stress.py): every failure fails closed."""

import copy

from bench import stress
from demo.chillar_pay import data, score_payment
from kasauti.compare.contract import Contract
from kasauti.verify.engine import VerifyInput, verify

RF = data.risk_features_v42()
CONTRACT = Contract.load(stress.CONTRACTS / "risk-features.yaml")
TRAFFIC = data.traffic(300)


def _v(cand=None, handler=score_payment.handler, corpus=TRAFFIC, base=RF):
    return verify(VerifyInput(handler=handler, profile="risk-features", baseline=base,
                              candidate=RF if cand is None else cand, corpus=corpus, contract=CONTRACT,
                              request_class=data.request_class)).verdict


def _mut(fn):
    c = copy.deepcopy(RF)
    fn(c)
    return c


def test_empty_corpus_is_inconclusive():
    assert _v(corpus=[]) == "INCONCLUSIVE"


def test_decline_everything_breaks_the_availability_budget():
    assert _v(_mut(lambda c: [x.update(decline_threshold=0.0) for x in c["categories"].values()])) == "BLOCKED"


def test_small_stricter_refresh_still_passes():
    assert _v(_mut(lambda c: c["device_rules"]["new_device"].update(velocity_limit_per_hour=5))) == "PASS"


def test_non_finite_numbers_block():
    top = data.category_names()[0]
    assert _v(_mut(lambda c: c["categories"][top].update(decline_threshold=float("nan")))) == "BLOCKED"


def test_missing_config_section_does_not_crash_the_engine():
    assert _v(_mut(lambda c: c.pop("device_rules"))) == "BLOCKED"


def test_service_failing_under_both_configs_is_never_pass():
    def crash(event, context=None):
        raise RuntimeError("down")
    harmful = _mut(lambda c: c["device_rules"]["new_device"].update(fallback="inherit", velocity_limit_per_hour=0))
    assert _v(harmful, handler=crash) == "INCONCLUSIVE"


def test_http_500_and_none_body_are_failures():
    assert _v(handler=lambda e, c=None: {"statusCode": 500, "body": {}}) == "INCONCLUSIVE"
    assert _v(handler=lambda e, c=None: {"statusCode": 200, "body": None}) == "INCONCLUSIVE"


def test_malformed_requests_do_not_crash_the_engine():
    odd = TRAFFIC[:50] + [{"payment_id": "odd"}, {"payment_id": "odd2", "amount": "x"}]
    assert _v(corpus=odd) in ("PASS", "INCONCLUSIVE")


def test_stress_quick_has_no_misses_or_crashes():
    s = stress.run(quick=True)["summary"]
    assert s["harmful_missed"] == 0 and s["engine_crashes"] == 0
    assert s["engine_ok"] == s["engine_cases"]
