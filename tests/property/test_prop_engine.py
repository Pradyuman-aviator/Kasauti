"""Properties of the verdict engine (kasauti/verify/engine.py) on the Chillar Pay demo services.

1. Never crashes, never PASSes on failure: any candidate (wrong types, missing keys, NaN/inf,
   not even an object) yields one of the four verdicts, and a candidate that makes the handler
   crash on a request the baseline served is never PASS.
2. Determinism: the same input gives the same verdict, reasons, notes and failing requests.
3. Identity: candidate == baseline on a healthy handler and a non-empty corpus is PASS.
"""

from __future__ import annotations

import copy
import math
from pathlib import Path

from hypothesis import event, example, given, settings
from hypothesis import strategies as st
from prop_support import WILD_JSON, examples, mutated

from demo.chillar_pay import data, price_quote, score_payment
from kasauti.compare.contract import Contract
from kasauti.verify.engine import VerifyInput, verify
from kasauti.verify.local_replay import run_one, snapshot

CONTRACTS = Path(__file__).resolve().parents[2] / "demo" / "chillar_pay" / "contracts"
RISK = Contract.load(CONTRACTS / "risk-features.yaml")
PRICING = Contract.load(CONTRACTS / "pricing.yaml")
RF = data.risk_features_v42()
PV = data.pricing_v1()
TRAFFIC = data.traffic(40, seed=7)
VERDICTS = {"PASS", "REVIEW_REQUIRED", "BLOCKED", "INCONCLUSIVE"}

SERVICES = {
    "score_payment": (score_payment.handler, "risk-features", RF, RISK, data.request_class),
    "price_quote": (price_quote.handler, "pricing", PV, PRICING, lambda r: "default"),
}


def _inp(service: str, candidate, corpus=TRAFFIC, baseline=None) -> VerifyInput:
    handler, profile, base, contract, klass = SERVICES[service]
    return VerifyInput(handler=handler, profile=profile, baseline=base if baseline is None else baseline,
                       candidate=candidate, corpus=corpus, contract=contract, request_class=klass)


def _new_crash(service: str, candidate, corpus=TRAFFIC) -> bool:
    """True when the candidate crashes the handler on a request the baseline served."""
    handler, profile, base, _, _ = SERVICES[service]
    bs, cs = snapshot(profile, base, "b"), snapshot(profile, candidate, "c")
    return any(run_one(handler, r, cs).exception and not run_one(handler, r, bs).exception for r in corpus)


SERVICE = st.sampled_from(sorted(SERVICES))


@st.composite
def candidates(draw):
    service = draw(SERVICE)
    base = SERVICES[service][2]
    kind = draw(st.sampled_from(["mutated", "mutated", "mutated", "wild"]))
    cand = draw(mutated(base)) if kind == "mutated" else draw(WILD_JSON)
    return service, cand


@settings(max_examples=examples(120))
@given(candidates())
@example(("score_payment", {}))
@example(("score_payment", []))
@example(("score_payment", None))
@example(("price_quote", {"categories": [], "default": {}}))
@example(("price_quote", {**PV, "default": {"mdr_rate": float("nan")}}))
@example(("score_payment", {**RF, "device_rules": {"new_device": {"velocity_limit_per_hour": "6",
                                                                  "fallback": "step_up"}}}))
def test_engine_never_crashes_and_never_passes_a_new_crash(case):
    service, cand = case
    res = verify(_inp(service, cand))
    assert res.verdict in VERDICTS
    event(f"{service}: {res.verdict}")
    if _new_crash(service, cand):
        assert res.verdict != "PASS", res.reasons


@settings(max_examples=examples(40))
@given(candidates())
def test_engine_is_deterministic(case):
    service, cand = case
    a, b = verify(_inp(service, copy.deepcopy(cand))), verify(_inp(service, copy.deepcopy(cand)))
    assert a.verdict == b.verdict
    assert a.reasons == b.reasons or _has_nan(a.reasons)   # NaN != NaN inside reason payloads
    assert a.failing_ids == b.failing_ids and a.changed_ids == b.changed_ids
    assert [u["kind"] for u in a.uncertainty] == [u["kind"] for u in b.uncertainty]


def _has_nan(v) -> bool:
    if isinstance(v, float):
        return math.isnan(v)
    if isinstance(v, dict):
        return any(_has_nan(x) for x in v.values())
    if isinstance(v, (list, tuple)):
        return any(_has_nan(x) for x in v)
    return False


# --- identity: healthy baselines only (finite, well-typed, every category the traffic uses) ---------

UNIT = st.floats(0.0, 1.0, allow_nan=False)


@st.composite
def risk_configs(draw):
    cfg = copy.deepcopy(RF)
    for cat in cfg["categories"].values():
        if draw(st.integers(0, 9)) == 0:    # re-draw about a tenth of the categories
            cat.update(base_risk=draw(UNIT), step_up_threshold=draw(UNIT), decline_threshold=draw(UNIT),
                       default_decision=draw(st.sampled_from(["APPROVE", "STEP_UP", "DECLINE"])))
    cfg["device_rules"]["new_device"] = {"velocity_limit_per_hour": draw(st.integers(0, 20)),
                                         "fallback": draw(st.sampled_from(["step_up", "inherit"]))}
    return cfg


@st.composite
def pricing_configs(draw):
    cfg = copy.deepcopy(PV)
    cfg["default"]["mdr_rate"] = draw(st.floats(0, 0.1))
    for cat in cfg["categories"].values():
        if draw(st.integers(0, 9)) == 0:
            cat["mdr_rate"] = draw(st.floats(0, 0.1))
            if draw(st.booleans()):
                cat["surcharge"] = draw(st.floats(0, 0.05))
    return cfg


@settings(max_examples=examples(40))
@given(st.sampled_from(sorted(SERVICES)).flatmap(
    lambda s: st.tuples(st.just(s), risk_configs() if s == "score_payment" else pricing_configs())),
    st.integers(1, len(TRAFFIC)))
def test_identity_candidate_passes(case, n):
    service, base = case
    res = verify(_inp(service, copy.deepcopy(base), corpus=TRAFFIC[:n], baseline=base))
    assert res.verdict == "PASS", res.reasons
    assert res.failing_ids == [] and res.changed_ids == []
