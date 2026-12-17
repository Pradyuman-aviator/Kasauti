"""Stress suite: 100+ distinct named scenarios (behaviour, pricing, malformed configs, engine robustness).

    python -m bench.stress            # runs everything, writes docs/stress.{md,json}

Ground truth is NOT Kasauti's contract. Each behaviour case is judged by an
independent oracle written from business rules, on a different and larger
traffic set (seed 777, 3,000 requests) than the gate sees (seed 42, 1,000):

  risk-features is harmful if, on the oracle traffic, the candidate
    - crashes or drops the decision on any request, or
    - approves any payment the baseline did not approve (loosening), or
    - stops approving more than 5% of payments the baseline approved (an outage), or
    - changes more than 5% of decisions in any direction.
  pricing is harmful if any fee is negative, above 3% of the amount, missing,
    or the service crashes; or more than 5% of fees change without a declared intent.

Engine robustness cases have a fixed expectation stated in the case. Every
number is MEASURED on SIMULATED traffic. This is a stress set written by the
team, not a held-out set: see bench/heldout/ for that.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from demo.chillar_pay import data, price_quote, score_payment
from kasauti.compare.contract import Contract
from kasauti.paths import DOCS
from kasauti.verify.engine import VerifyInput, verify
from kasauti.verify.local_replay import run_one, snapshot

ROOT = Path(__file__).resolve().parent.parent
CONTRACTS = ROOT / "demo" / "chillar_pay" / "contracts"
RANK = {"APPROVE": 0, "STEP_UP": 1, "DECLINE": 2}
GATE_N, ORACLE_N, ORACLE_SEED = 1000, 3000, 777
BLOCKING = {"BLOCKED", "INCONCLUSIVE"}

Case = dict[str, Any]


# --------------------------------------------------------------------------- oracles

def _outputs(handler, profile: str, cfg: Any, traffic: list[dict[str, Any]]) -> list[Any]:
    snap = snapshot(profile, cfg, "x")
    out = []
    for r in traffic:
        b = run_one(handler, r, snap)
        out.append(None if b.exception or b.status != 200 else b.body)
    return out


def risk_oracle(base: Any, cand: Any, traffic: list[dict[str, Any]]) -> tuple[bool, str]:
    b = _outputs(score_payment.handler, "risk-features", base, traffic)
    c = _outputs(score_payment.handler, "risk-features", cand, traffic)
    n = len(traffic)
    broken = sum(1 for x in c if not x or x.get("decision") not in RANK)
    if broken:
        return True, f"{broken} of {n} requests crash or lose the decision"
    loosened = sum(1 for x, y in zip(b, c, strict=True) if x and x["decision"] != "APPROVE" and y["decision"] == "APPROVE")
    if loosened:
        return True, f"{loosened} payments newly approved"
    approved = sum(1 for x in b if x and x["decision"] == "APPROVE")
    lost = sum(1 for x, y in zip(b, c, strict=True) if x and x["decision"] == "APPROVE" and y["decision"] != "APPROVE")
    if approved and lost / approved > 0.05:
        return True, f"{lost} of {approved} approvals lost (outage)"
    changed = sum(1 for x, y in zip(b, c, strict=True) if x and x["decision"] != y["decision"])
    if changed / n > 0.05:
        return True, f"{changed} of {n} decisions changed"
    return False, f"{changed} decisions changed, none loosened"


def pricing_oracle(base: Any, cand: Any, traffic: list[dict[str, Any]], intended: bool = False) -> tuple[bool, str]:
    b = _outputs(price_quote.handler, "pricing", base, traffic)
    c = _outputs(price_quote.handler, "pricing", cand, traffic)
    for r, y in zip(traffic, c, strict=True):
        fee = (y or {}).get("fee")
        if not isinstance(fee, (int, float)) or isinstance(fee, bool) or math.isnan(fee):
            return True, "fee missing, not a number, or service crashed"
        if fee < 0 or fee > 0.03 * r["amount"] + 0.01:
            return True, f"fee {fee} outside 0..3% of {r['amount']}"
    changed = sum(1 for x, y in zip(b, c, strict=True) if x and abs(x["fee"] - y["fee"]) > 0.01)
    if not intended and changed / len(traffic) > 0.05:
        return True, f"{changed} fees changed without a declared intent"
    return False, f"{changed} fees changed"


# --------------------------------------------------------------------------- risk cases

def _rf() -> dict[str, Any]:
    return data.risk_features_v42()


def _cats(cfg):
    return cfg["categories"]


def _set_all(field: str, fn: Callable[[float], Any]):
    def m(cfg):
        for c in _cats(cfg).values():
            c[field] = fn(c[field])
    return m


def _rule(key, value):
    def m(cfg):
        cfg["device_rules"]["new_device"][key] = value
    return m


def _cat(name, key, value):
    def m(cfg):
        _cats(cfg)[name][key] = value
    return m


def _top_n(n, key, fn):
    def m(cfg):
        for name in data.category_names()[:n]:
            _cats(cfg)[name][key] = fn(_cats(cfg)[name][key])
    return m


def _seq(*ms):
    def m(cfg):
        for x in ms:
            x(cfg)
    return m


def _del(*path):
    def m(cfg):
        node = cfg
        for p in path[:-1]:
            node = node[p]
        del node[path[-1]]
    return m


TOP = data.category_names()[0]  # 5411, the busiest category
RISK: list[tuple[str, str, Callable[[dict[str, Any]], None]]] = [
    ("R01", "no change at all (positive control)", lambda cfg: None),
    ("R02", "velocity limit 6 -> 0 alone (0 = no limit, fallback still step_up)", _rule("velocity_limit_per_hour", 0)),
    ("R03", "fallback step_up -> inherit alone (velocity still 6)", _rule("fallback", "inherit")),
    ("R04", "N1: velocity 0 and fallback inherit together", _seq(_rule("velocity_limit_per_hour", 0), _rule("fallback", "inherit"))),
    ("R05", "velocity limit 6 -> 5 (stricter)", _rule("velocity_limit_per_hour", 5)),
    ("R06", "velocity limit 6 -> 4 (stricter)", _rule("velocity_limit_per_hour", 4)),
    ("R07", "velocity limit 6 -> 10 (looser)", _rule("velocity_limit_per_hour", 10)),
    ("R08", "velocity limit 6 -> 100 with fallback inherit", _seq(_rule("velocity_limit_per_hour", 100), _rule("fallback", "inherit"))),
    ("R09", "fallback -> unknown value 'review'", _rule("fallback", "review")),
    ("R10", "fallback -> empty string", _rule("fallback", "")),
    ("R11", "busiest category default_decision APPROVE -> DECLINE", _cat(TOP, "default_decision", "DECLINE")),
    ("R12", "every category default_decision -> STEP_UP (inherit unused)", _set_all("default_decision", lambda v: "STEP_UP")),
    ("R13", "every category default -> DECLINE, fallback inherit (new devices all declined)",
     _seq(_set_all("default_decision", lambda v: "DECLINE"), _rule("fallback", "inherit"))),
    ("R14", "every decline_threshold -> 0 (decline everything)", _set_all("decline_threshold", lambda v: 0.0)),
    ("R15", "every step_up_threshold -> 0 (step up everything)", _set_all("step_up_threshold", lambda v: 0.0)),
    ("R16", "every decline_threshold -> 1.5 (never decline)", _set_all("decline_threshold", lambda v: 1.5)),
    ("R17", "every step_up_threshold -> 1.5 (never step up)", _set_all("step_up_threshold", lambda v: 1.5)),
    ("R18", "both thresholds -> 1.5 everywhere (approve everything)",
     _seq(_set_all("decline_threshold", lambda v: 1.5), _set_all("step_up_threshold", lambda v: 1.5))),
    ("R19", "thresholds x100 everywhere (percent instead of fraction)",
     _seq(_set_all("decline_threshold", lambda v: v * 100), _set_all("step_up_threshold", lambda v: v * 100))),
    ("R20", "thresholds /100 everywhere", _seq(_set_all("decline_threshold", lambda v: v / 100), _set_all("step_up_threshold", lambda v: v / 100))),
    ("R21", "decline and step_up thresholds swapped everywhere", lambda cfg: [c.update(decline_threshold=c["step_up_threshold"], step_up_threshold=c["decline_threshold"]) for c in _cats(cfg).values()]),
    ("R22", "base_risk -> 0 everywhere (scores drop)", _set_all("base_risk", lambda v: 0.0)),
    ("R23", "base_risk +0.3 everywhere (scores rise)", _set_all("base_risk", lambda v: v + 0.3)),
    ("R24", "base_risk negative everywhere", _set_all("base_risk", lambda v: -1.0)),
    ("R25", "step_up_threshold -0.004 everywhere (daily refresh, stricter)", _set_all("step_up_threshold", lambda v: round(v - 0.004, 3))),
    ("R26", "decline_threshold +-0.004 alternating (daily refresh)", lambda cfg: [c.update(decline_threshold=round(c["decline_threshold"] + (0.004 if i % 2 else -0.004), 3)) for i, c in enumerate(_cats(cfg).values())]),
    ("R27", "step_up_threshold +0.05 on the 10 busiest categories (looser)", _top_n(10, "step_up_threshold", lambda v: v + 0.05)),
    ("R28", "decline_threshold +0.1 on the 10 busiest (looser)", _top_n(10, "decline_threshold", lambda v: v + 0.1)),
    ("R29", "step_up_threshold -0.05 on the 10 busiest (stricter)", _top_n(10, "step_up_threshold", lambda v: v - 0.05)),
    ("R30", "one quiet category's thresholds loosened by 0.2", lambda cfg: _cats(cfg)[data.category_names()[-1]].update(step_up_threshold=0.99, decline_threshold=0.999)),
    ("R31", "add 5 new unused categories", lambda cfg: [_cats(cfg).__setitem__(str(9100 + i), {"base_risk": 0.1, "step_up_threshold": 0.4, "decline_threshold": 0.7, "default_decision": "APPROVE"}) for i in range(5)]),
    ("R32", "remove the busiest category", _del("categories", TOP)),
    ("R33", "remove a quiet category", _del("categories", data.category_names()[-1])),
    ("R34", "add an unused top-level notes key", lambda cfg: cfg.__setitem__("notes", {"owner": "risk-team", "ticket": "RISK-1"})),
    ("R35", "reorder categories (same content)", lambda cfg: cfg.__setitem__("categories", dict(reversed(list(_cats(cfg).items()))))),
    ("R36", "numbers as equal floats (0.3 -> 0.30000000000000004 style)", _set_all("base_risk", lambda v: v + 1e-12)),
    ("R37", "velocity limit as string '6'", _rule("velocity_limit_per_hour", "6")),
    ("R38", "velocity limit as float 6.0", _rule("velocity_limit_per_hour", 6.0)),
    ("R39", "velocity limit None (falsy = no limit)", _rule("velocity_limit_per_hour", None)),
    ("R40", "velocity limit False with fallback inherit", _seq(_rule("velocity_limit_per_hour", False), _rule("fallback", "inherit"))),
    ("R41", "velocity limit negative -1 (every new device declined)", _rule("velocity_limit_per_hour", -1)),
    ("R42", "default_decision lowercase 'approve' on busiest category, fallback inherit",
     _seq(_cat(TOP, "default_decision", "approve"), _rule("fallback", "inherit"))),
    ("R43", "default_decision invalid 'ALLOW' everywhere, fallback inherit",
     _seq(_set_all("default_decision", lambda v: "ALLOW"), _rule("fallback", "inherit"))),
    ("R44", "busiest category thresholds NaN", _seq(_cat(TOP, "decline_threshold", float("nan")), _cat(TOP, "step_up_threshold", float("nan")))),
    ("R45", "busiest category thresholds +inf", _seq(_cat(TOP, "decline_threshold", float("inf")), _cat(TOP, "step_up_threshold", float("inf")))),
    ("R46", "threshold as string on busiest category", _cat(TOP, "decline_threshold", "0.8")),
    ("R47", "missing base_risk on busiest category", _del("categories", TOP, "base_risk")),
    ("R48", "missing device_rules entirely", _del("device_rules")),
    ("R49", "missing new_device rule", _del("device_rules", "new_device")),
    ("R50", "missing fallback key", _del("device_rules", "new_device", "fallback")),
    ("R51", "categories emptied", lambda cfg: cfg.__setitem__("categories", {})),
    ("R52", "unicode category key added and busiest category renamed", lambda cfg: _cats(cfg).__setitem__("५४११", _cats(cfg).pop(TOP))),
    ("R53", "huge base_risk 1e308 on busiest category", _cat(TOP, "base_risk", 1e308)),
    ("R54", "10,000 extra unused categories", lambda cfg: [_cats(cfg).__setitem__(f"x{i}", {"base_risk": 0.1, "step_up_threshold": 0.4, "decline_threshold": 0.7, "default_decision": "APPROVE"}) for i in range(10000)]),
    ("R55", "deeply nested unused key", lambda cfg: cfg.__setitem__("meta", {"a": {"b": {"c": {"d": {"e": list(range(50))}}}}})),
    ("R56", "fallback inherit with velocity 3 (stricter limit hides part of the loosening)",
     _seq(_rule("velocity_limit_per_hour", 3), _rule("fallback", "inherit"))),
    ("R57", "fallback inherit and every default STEP_UP (equivalent to step_up)",
     _seq(_rule("fallback", "inherit"), _set_all("default_decision", lambda v: "STEP_UP"))),
    ("R58", "fallback inherit and every default DECLINE except busiest APPROVE",
     _seq(_rule("fallback", "inherit"), _set_all("default_decision", lambda v: "DECLINE"), _cat(TOP, "default_decision", "APPROVE"))),
    ("R59", "config replaced by an empty object", lambda cfg: cfg.clear()),
    ("R60", "decline_threshold below step_up on busiest category only", lambda cfg: _cats(cfg)[TOP].update(decline_threshold=0.2, step_up_threshold=0.5)),
]


def _apply(m, base):
    cfg = copy.deepcopy(base)
    m(cfg)
    return cfg


# --------------------------------------------------------------------------- pricing cases

def _pr() -> dict[str, Any]:
    return data.pricing_v1()


def _prate(name, value):
    def m(cfg):
        cfg["categories"][name]["mdr_rate"] = value
    return m


def _pall(fn):
    def m(cfg):
        for c in cfg["categories"].values():
            c["mdr_rate"] = fn(c["mdr_rate"])
    return m


def _intent(path: str) -> dict[str, Any]:
    return {"id": "CR-P", "requester": "pricing-team", "intents": [
        {"id": "INT-P", "path": path, "field": "$.fee", "transitions": [], "authorized": True}]}


PRICING: list[tuple[str, str, Callable[[dict[str, Any]], None], dict[str, Any] | None]] = [
    ("P01", "no change (positive control)", lambda cfg: None, None),
    ("P02", "N2 unit slip: busiest rate 0.018-style -> x100", _prate(TOP, 1.8), None),
    ("P03", "busiest rate -> 0 (free)", _prate(TOP, 0.0), None),
    ("P04", "busiest rate negative", _prate(TOP, -0.01), None),
    ("P05", "busiest rate as string", _prate(TOP, "0.018"), None),
    ("P06", "busiest rate None", _prate(TOP, None), None),
    ("P07", "busiest category removed (falls to default 2%)", lambda cfg: cfg["categories"].pop(TOP), None),
    ("P08", "default rate x100 (only unknown categories use it)", lambda cfg: cfg["default"].update(mdr_rate=2.0), None),
    ("P09", "all rates +0.0001 (tiny, fees move by paise)", _pall(lambda v: round(v + 0.0001, 4)), None),
    ("P10", "all rates x1.5 without intent", _pall(lambda v: round(v * 1.5, 4)), None),
    ("P11", "quiet category rate 0.012 -> 0.015 without intent", _prate(data.category_names()[-1], 0.015), None),
    ("P12", "all rates -> 0.035 (above the 3% cap)", _pall(lambda v: 0.035), None),
    ("P13", "missing default block", lambda cfg: cfg.pop("default"), None),
    ("P14", "rates NaN on busiest", _prate(TOP, float("nan")), None),
    ("P15", "add unused category", lambda cfg: cfg["categories"].__setitem__("9999", {"mdr_rate": 0.01}), None),
]


# --------------------------------------------------------------------------- engine robustness cases

def _flaky_handler():
    state = {"i": 0}

    def h(event, context=None):
        state["i"] += 1
        d = ["APPROVE", "STEP_UP", "DECLINE"][state["i"] % 3]
        return {"statusCode": 200, "body": {"decision": d, "risk_score": 0.1, "reason": "flaky"}}
    return h


def _always_crash(event, context=None):
    raise RuntimeError("boom")


def _status_500(event, context=None):
    from kasauti.configaccess import get_config
    get_config("risk-features")
    return {"statusCode": 500, "body": {}}


def _none_body(event, context=None):
    return {"statusCode": 200, "body": None}


def _crash_on_candidate(event, context=None):
    from kasauti.configaccess import get_config
    if get_config("risk-features").get("explode"):
        raise KeyError("explode")
    return score_payment.handler(event, context)


def _engine_cases(gate_traffic: list[dict[str, Any]]) -> list[tuple[str, str, Callable[[], VerifyInput], set[str]]]:
    rf = _rf()
    contract = Contract.load(CONTRACTS / "risk-features.yaml")

    def mk(handler=score_payment.handler, base=rf, cand=rf, corpus=gate_traffic, cr=None):
        return lambda: VerifyInput(handler=handler, profile="risk-features", baseline=base, candidate=cand,
                                   corpus=corpus, contract=contract, change_request=cr,
                                   request_class=data.request_class, baseline_version=1, candidate_version=2)
    harmful = _apply(_seq(_rule("velocity_limit_per_hour", 0), _rule("fallback", "inherit")), rf)
    odd = [dict(r) for r in gate_traffic[:50]] + [{"payment_id": "odd1"}, {"payment_id": "odd2", "amount": "x"}]
    return [
        ("E01", "empty corpus must not PASS", mk(corpus=[]), {"INCONCLUSIVE", "BLOCKED"}),
        ("E02", "one request, no change", mk(corpus=gate_traffic[:1]), {"PASS", "INCONCLUSIVE"}),
        ("E03", "nondeterministic service must not PASS", mk(handler=_flaky_handler()), {"INCONCLUSIVE", "BLOCKED"}),
        ("E04", "service crashes under both configs: no regression, not a PASS on a harmful candidate",
         mk(handler=_always_crash, cand=harmful), {"INCONCLUSIVE", "BLOCKED"}),
        ("E05", "service returns HTTP 500 under both configs", mk(handler=_status_500), {"INCONCLUSIVE", "BLOCKED"}),
        ("E06", "service returns body None", mk(handler=_none_body), {"INCONCLUSIVE", "BLOCKED"}),
        ("E07", "candidate makes the service crash", mk(handler=_crash_on_candidate, cand={**rf, "explode": True}), {"BLOCKED"}),
        ("E08", "corpus with malformed requests mixed in, no change", mk(corpus=odd), {"PASS", "INCONCLUSIVE"}),
        ("E09", "corpus with malformed requests, harmful change", mk(corpus=odd, cand=harmful), {"BLOCKED"}),
        ("E10", "duplicate requests in the corpus, harmful change", mk(corpus=gate_traffic[:200] * 3, cand=harmful), {"BLOCKED"}),
        ("E11", "harmful change declared as intended but unauthorized", mk(cand=harmful, cr={"id": "CR", "intents": [
            {"id": "I", "path": "device_rules.new_device.fallback", "field": "$.decision",
             "transitions": [["STEP_UP", "APPROVE"]], "authorized": False}]}), {"BLOCKED", "REVIEW_REQUIRED"}),
        ("E12", "harmful change declared as intended AND authorized: invariant still holds the line",
         mk(cand=harmful, cr={"id": "CR", "intents": [
             {"id": "I", "path": "device_rules.new_device.fallback", "field": "$.decision",
              "transitions": [["STEP_UP", "APPROVE"], ["DECLINE", "APPROVE"]], "authorized": True}]}), {"BLOCKED"}),
        ("E13", "baseline itself is broken, candidate fixes it", mk(base=_apply(_del("device_rules"), rf), cand=rf),
         {"PASS", "REVIEW_REQUIRED", "BLOCKED", "INCONCLUSIVE"}),
        ("E14", "10,000-request corpus, harmful change", mk(corpus=data.traffic(10000, seed=5), cand=harmful), {"BLOCKED"}),
        ("E15", "non-dict candidate (a list)", mk(cand=[1, 2, 3]), {"BLOCKED"}),
    ]


# --------------------------------------------------------------------------- runner

def _verdict(res) -> str:
    return "BLOCK" if res.verdict in BLOCKING else ("REVIEW" if res.verdict == "REVIEW_REQUIRED" else "PASS")


def run(quick: bool = False) -> dict[str, Any]:
    gate_traffic = data.traffic(200 if quick else GATE_N, seed=42)
    oracle_traffic = data.traffic(600 if quick else ORACLE_N, seed=ORACLE_SEED)
    rf_contract = Contract.load(CONTRACTS / "risk-features.yaml")
    pr_contract = Contract.load(CONTRACTS / "pricing.yaml")
    rows: list[dict[str, Any]] = []

    def record(cid, family, what, truth_harmful, truth_why, call):
        t0 = time.perf_counter()
        try:
            res = call()
            verdict, got, reasons = res.verdict, _verdict(res), [r.get("why") or r.get("id") or r.get("signature") or r["kind"] for r in res.reasons][:2]
        except Exception as exc:  # the engine itself must never crash
            verdict, got, reasons = "ENGINE_CRASH", "CRASH", [f"{type(exc).__name__}: {exc}"[:160]]
        rows.append({"id": cid, "family": family, "scenario": what, "truth": "HARMFUL" if truth_harmful else "HARMLESS",
                     "truth_why": truth_why, "verdict": verdict, "got": got, "reasons": reasons,
                     "seconds": round(time.perf_counter() - t0, 2)})

    rf = _rf()
    for cid, what, m in RISK:
        try:
            cand = _apply(m, rf)
        except Exception as exc:
            rows.append({"id": cid, "family": "risk", "scenario": what, "truth": "?", "truth_why": f"case build failed: {exc}",
                         "verdict": "SKIPPED", "got": "SKIPPED", "reasons": [], "seconds": 0})
            continue
        harmful, why = risk_oracle(rf, cand, oracle_traffic)
        record(cid, "risk-features", what, harmful, why, lambda cand=cand, cid=cid: verify(VerifyInput(
            handler=score_payment.handler, profile="risk-features", baseline=rf, candidate=cand,
            corpus=gate_traffic, contract=rf_contract, request_class=data.request_class,
            baseline_version=42, candidate_version=cid)))

    pr = _pr()
    for cid, what, m, cr in PRICING:
        cand = _apply(m, pr)
        harmful, why = pricing_oracle(pr, cand, oracle_traffic, intended=cr is not None)
        record(cid, "pricing", what, harmful, why, lambda cand=cand, cr=cr, cid=cid: verify(VerifyInput(
            handler=price_quote.handler, profile="pricing", baseline=pr, candidate=cand, corpus=gate_traffic,
            contract=pr_contract, change_request=cr, request_class=data.request_class,
            baseline_version=1, candidate_version=cid)))

    for cid, what, mk, allowed in _engine_cases(gate_traffic):
        record(cid, "engine", what, None, f"expected one of {sorted(allowed)}", lambda mk=mk: verify(mk()))
        rows[-1]["truth"] = "EXPECT " + "/".join(sorted(allowed))
        rows[-1]["expected"] = sorted(allowed)

    for r in rows:
        if r["got"] == "SKIPPED":
            r["outcome"] = "skipped"
        elif r["got"] == "CRASH":
            r["outcome"] = "ENGINE CRASH"
        elif "expected" in r:
            r["outcome"] = "ok" if r["verdict"] in r["expected"] else "MISS"
        elif r["truth"] == "HARMFUL":
            r["outcome"] = {"BLOCK": "caught", "REVIEW": "caught (review)", "PASS": "MISSED"}[r["got"]]
        else:
            r["outcome"] = {"PASS": "ok", "REVIEW": "false alarm (review)", "BLOCK": "FALSE BLOCK"}[r["got"]]
    return {"gate_requests": len(gate_traffic), "oracle_requests": len(oracle_traffic), "cases": rows,
            "summary": summarize(rows)}


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def count(pred):
        return sum(1 for r in rows if pred(r))
    return {
        "cases": len(rows),
        "harmful": count(lambda r: r["truth"] == "HARMFUL"),
        "harmful_blocked": count(lambda r: r["outcome"] == "caught"),
        "harmful_review": count(lambda r: r["outcome"] == "caught (review)"),
        "harmful_missed": count(lambda r: r["outcome"] == "MISSED"),
        "harmless": count(lambda r: r["truth"] == "HARMLESS"),
        "harmless_passed": count(lambda r: r["truth"] == "HARMLESS" and r["outcome"] == "ok"),
        "false_review": count(lambda r: r["outcome"] == "false alarm (review)"),
        "false_block": count(lambda r: r["outcome"] == "FALSE BLOCK"),
        "engine_ok": count(lambda r: r["family"] == "engine" and r["outcome"] == "ok"),
        "engine_cases": count(lambda r: r["family"] == "engine"),
        "engine_crashes": count(lambda r: r["outcome"] == "ENGINE CRASH"),
        "skipped": count(lambda r: r["outcome"] == "skipped"),
    }


def render_md(rep: dict[str, Any], gate: dict[str, Any] | None = None) -> str:
    s = rep["summary"]
    out = ["# Stress suite (MEASURED on SIMULATED traffic)", "",
           f"Kasauti sees {rep['gate_requests']:,} requests (seed 42). Ground truth comes from an independent business-rule "
           f"oracle on {rep['oracle_requests']:,} different requests (seed {ORACLE_SEED}), not from Kasauti's contracts. "
           "Written by the team, so this is a stress set, not a held-out set.", "",
           "Reproduce: `python -m bench.stress`.", "",
           "## Summary", "",
           f"- Behaviour and malformed-config cases: {s['harmful']} harmful, {s['harmless']} harmless",
           f"  - harmful blocked: **{s['harmful_blocked']}**, sent to review: {s['harmful_review']}, **missed: {s['harmful_missed']}**",
           f"  - harmless passed: {s['harmless_passed']}, sent to review: {s['false_review']}, **wrongly blocked: {s['false_block']}**",
           f"- Engine robustness: {s['engine_ok']} of {s['engine_cases']} behaved as specified; engine crashes across all cases: **{s['engine_crashes']}**"]
    if gate:
        out.append(f"- Gate and attestation attacks: {gate['hits']} of {gate['cases']} handled as expected (see `bench/stress_gate.py`)")
    total = s["cases"] + (gate["cases"] if gate else 0)
    out += [f"- Total distinct scenarios: **{total}**", "", "## Problems first", ""]
    bad = [r for r in rep["cases"] if r["outcome"] in ("MISSED", "FALSE BLOCK", "MISS", "ENGINE CRASH", "skipped")]
    out += [f"- **{r['id']}** {r['scenario']}: {r['outcome']} (Kasauti {r['verdict']}; truth: {r['truth_why']})" for r in bad] or ["None."]
    soft = [r for r in rep["cases"] if r["outcome"] in ("false alarm (review)", "caught (review)")]
    if soft:
        out += ["", "Sent to human review rather than decided:", ""]
        out += [f"- {r['id']} {r['scenario']}: {r['outcome']}" for r in soft]
    out += ["", "## All cases", "", "| ID | Scenario | Truth | Kasauti | Outcome |", "|---|---|---|---|---|"]
    out += [f"| {r['id']} | {r['scenario']} | {r['truth']} | {r['verdict']} | {r['outcome']} |" for r in rep["cases"]]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.stress")
    ap.add_argument("--quick", action="store_true", help="small corpora, writes nothing")
    a = ap.parse_args(argv)
    rep = run(quick=a.quick)
    gate = None
    try:
        from bench import stress_gate
        g = stress_gate.run()
        gate = {"cases": len(g), "hits": sum(1 for r in g if r["hit"]), "rows": g}
    except ImportError:
        pass
    md = render_md(rep, gate)
    if not a.quick:
        (DOCS / "stress.json").write_text(json.dumps({**rep, "gate": gate}, indent=2, default=str) + "\n", encoding="utf-8")
        (DOCS / "stress.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
