"""1,000 generated scenarios: random compositions of 1-4 config edits, judged by an independent oracle.

    python -m bench.fuzz1000              # 1,000 scenarios, seed 2026, writes docs/fuzz1000.{md,json}
    python -m bench.fuzz1000 -n 50        # quick

Each scenario draws 1-4 edits from a library of edit kinds (rule values, wrong
types, threshold shifts and scalings, NaN/inf, unit slips, decision flips,
added/removed categories, missing keys; for pricing, rates, surcharges and the
default). Ground truth is the business-rule oracle in bench/stress.py on 1,500
requests (seed 777); Kasauti sees 500 different requests (seed 42).

These scenarios were generated AFTER the engine fixes that bench/stress.py
prompted and were not used to tune anything. Every number is MEASURED on
SIMULATED traffic.
"""

from __future__ import annotations

import argparse
import copy
import json
import random
import time
from collections import Counter
from pathlib import Path
from typing import Any

from bench.stress import BLOCKING, CONTRACTS, pricing_oracle, risk_oracle
from demo.chillar_pay import data, price_quote, score_payment
from kasauti.compare.contract import Contract
from kasauti.paths import DOCS
from kasauti.verify.engine import VerifyInput, verify

ROOT = Path(__file__).resolve().parent.parent
NAMES = data.category_names()
WEIGHTS = [1.0 / (i + 1) ** 0.5 for i in range(len(NAMES))]
ODD_VALUES = [0, 1, 1.5, -1, float("nan"), float("inf"), "0.5", None, True, [], {}]


def _pick_cats(rng: random.Random) -> list[str]:
    k = rng.choice([1, 1, 1, 3, 10, len(NAMES)])
    if k >= len(NAMES):
        return list(NAMES)
    return list({rng.choices(NAMES, WEIGHTS)[0] for _ in range(k)})


# --------------------------------------------------------------------------- risk-features edits

def r_velocity(rng, cfg):
    v = rng.choice([-1, 0, 1, 2, 3, 4, 5, 7, 8, 10, 20, 100, None, "6", 6.0, False])
    cfg.setdefault("device_rules", {}).setdefault("new_device", {})["velocity_limit_per_hour"] = v
    return f"velocity_limit={v!r}"


def r_fallback(rng, cfg):
    v = rng.choice(["inherit", "inherit", "review", "", None, "STEP_UP", "decline"])
    cfg.setdefault("device_rules", {}).setdefault("new_device", {})["fallback"] = v
    return f"fallback={v!r}"


def r_shift(rng, cfg):
    fld = rng.choice(["base_risk", "step_up_threshold", "decline_threshold"])
    d = round(rng.choice([-0.3, -0.1, -0.05, -0.01, -0.004, 0.004, 0.01, 0.05, 0.1, 0.3]), 3)
    cats = _pick_cats(rng)
    for c in cats:
        if c in cfg.get("categories", {}) and isinstance(cfg["categories"][c].get(fld), (int, float)):
            cfg["categories"][c][fld] = round(cfg["categories"][c][fld] + d, 4)
    return f"{fld}{d:+} on {len(cats)} cats"


def r_scale(rng, cfg):
    fld = rng.choice(["base_risk", "step_up_threshold", "decline_threshold"])
    m = rng.choice([0.01, 0.5, 0.9, 1.1, 2, 100])
    cats = _pick_cats(rng)
    for c in cats:
        if c in cfg.get("categories", {}) and isinstance(cfg["categories"][c].get(fld), (int, float)):
            cfg["categories"][c][fld] = cfg["categories"][c][fld] * m
    return f"{fld}x{m} on {len(cats)} cats"


def r_odd_value(rng, cfg):
    fld = rng.choice(["base_risk", "step_up_threshold", "decline_threshold", "default_decision"])
    v = rng.choice(ODD_VALUES)
    c = rng.choices(NAMES, WEIGHTS)[0]
    if c in cfg.get("categories", {}):
        cfg["categories"][c][fld] = v
    return f"{c}.{fld}={v!r}"


def r_default(rng, cfg):
    v = rng.choice(["APPROVE", "STEP_UP", "DECLINE", "approve", "ALLOW"])
    cats = _pick_cats(rng)
    for c in cats:
        if c in cfg.get("categories", {}):
            cfg["categories"][c]["default_decision"] = v
    return f"default_decision={v} on {len(cats)} cats"


def r_swap(rng, cfg):
    cats = _pick_cats(rng)
    for c in cats:
        x = cfg.get("categories", {}).get(c)
        if x and "step_up_threshold" in x and "decline_threshold" in x:
            x["step_up_threshold"], x["decline_threshold"] = x["decline_threshold"], x["step_up_threshold"]
    return f"swap thresholds on {len(cats)} cats"


def r_remove_cat(rng, cfg):
    cats = _pick_cats(rng)[: rng.choice([1, 1, 3])]
    for c in cats:
        cfg.get("categories", {}).pop(c, None)
    return f"remove {len(cats)} cats"


def r_add_cat(rng, cfg):
    k = rng.choice([1, 5, 50])
    for _ in range(k):
        cfg.setdefault("categories", {})[f"{9000 + rng.randrange(900)}"] = {
            "base_risk": 0.1, "step_up_threshold": 0.4, "decline_threshold": 0.7, "default_decision": "APPROVE"}
    return f"add {k} unused cats"


def r_drop_key(rng, cfg):
    path = rng.choice([("device_rules",), ("device_rules", "new_device"), ("device_rules", "new_device", "fallback"),
                       ("categories", NAMES[0], "base_risk"), ("categories", NAMES[1], "decline_threshold")])
    node = cfg
    for p in path[:-1]:
        node = node.get(p, {}) if isinstance(node, dict) else {}
    if isinstance(node, dict):
        node.pop(path[-1], None)
    return "drop " + ".".join(path)


def r_harmless_meta(rng, cfg):
    cfg.setdefault("notes", {})[f"n{rng.randrange(1000)}"] = rng.choice(["refresh", "owner: risk", "⚠ review"])
    return "add notes"


RISK_EDITS = [r_velocity, r_fallback, r_shift, r_shift, r_scale, r_odd_value, r_default, r_swap,
              r_remove_cat, r_add_cat, r_drop_key, r_harmless_meta, r_harmless_meta]


# --------------------------------------------------------------------------- pricing edits

def p_rate(rng, cfg):
    op = rng.choice(["add", "mul", "set"])
    cats = _pick_cats(rng)
    v = None
    for c in cats:
        x = cfg["categories"].get(c)
        if not x:
            continue
        if op == "add":
            v = rng.choice([-0.01, -0.001, 0.0001, 0.001, 0.005])
            x["mdr_rate"] = round(x["mdr_rate"] + v, 5) if isinstance(x["mdr_rate"], (int, float)) else x["mdr_rate"]
        elif op == "mul":
            v = rng.choice([0, 0.5, 1.01, 1.5, 100])
            x["mdr_rate"] = x["mdr_rate"] * v if isinstance(x["mdr_rate"], (int, float)) else x["mdr_rate"]
        else:
            v = rng.choice(ODD_VALUES + [0.035, 0.029])
            x["mdr_rate"] = v
    return f"mdr_rate {op} {v!r} on {len(cats)} cats"


def p_surcharge(rng, cfg):
    v = rng.choice([0.0005, 0.002, 0.01, 0.03, -0.01])
    cats = _pick_cats(rng)
    for c in cats:
        if c in cfg["categories"]:
            cfg["categories"][c]["surcharge"] = v
    return f"surcharge={v} on {len(cats)} cats"


def p_default(rng, cfg):
    v = rng.choice([0.0, 0.02, 0.025, 2.0, None])
    cfg.setdefault("default", {})["mdr_rate"] = v
    return f"default.mdr_rate={v!r}"


def p_remove(rng, cfg):
    cats = _pick_cats(rng)[:3]
    for c in cats:
        cfg["categories"].pop(c, None)
    return f"remove {len(cats)} pricing cats"


def p_meta(rng, cfg):
    cfg.setdefault("notes", {})["v"] = rng.randrange(100)
    return "add notes"


PRICING_EDITS = [p_rate, p_rate, p_surcharge, p_default, p_remove, p_meta, p_meta]


# --------------------------------------------------------------------------- runner

def generate(n: int, seed: int = 2026) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    out = []
    for i in range(n):
        profile = "pricing" if rng.random() < 0.25 else "risk-features"
        edits = PRICING_EDITS if profile == "pricing" else RISK_EDITS
        k = rng.choice([1, 1, 2, 2, 3, 4])
        out.append({"id": f"F{i + 1:04d}", "profile": profile,
                    "edits": [(rng.randrange(len(edits)), rng.randrange(1 << 30)) for _ in range(k)]})
    return out


def build(case: dict[str, Any]) -> tuple[Any, Any, list[str]]:
    if case["profile"] == "pricing":
        base, lib = data.pricing_v1(), PRICING_EDITS
    else:
        base, lib = data.risk_features_v42(), RISK_EDITS
    cand = copy.deepcopy(base)
    desc = [lib[k](random.Random(s), cand) for k, s in case["edits"]]
    return base, cand, desc


def context(gate_n: int = 500, oracle_n: int = 1500) -> dict[str, Any]:
    """What every judged scenario shares: the gate corpus, the oracle corpus, contracts and handlers."""
    return {"gate": data.traffic(gate_n, seed=42), "oracle": data.traffic(oracle_n, seed=777),
            "contracts": {"risk-features": Contract.load(CONTRACTS / "risk-features.yaml"),
                          "pricing": Contract.load(CONTRACTS / "pricing.yaml")},
            "handlers": {"risk-features": score_payment.handler, "pricing": price_quote.handler}}


def judge(cid: str, profile: str, base: Any, cand: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    """Oracle truth vs Kasauti's verdict for one candidate config."""
    try:
        harmful, why = (risk_oracle if profile == "risk-features" else pricing_oracle)(base, cand, ctx["oracle"])
    except Exception as exc:  # noqa: BLE001 - the oracle runs the real service, which may crash on garbage
        harmful, why = True, f"service crashes under the candidate: {type(exc).__name__}"
    if base == cand:
        harmful, why = False, "no effective change"
    try:
        res = verify(VerifyInput(handler=ctx["handlers"][profile], profile=profile, baseline=base, candidate=cand,
                                 corpus=ctx["gate"], contract=ctx["contracts"][profile],
                                 request_class=data.request_class, baseline_version="base", candidate_version=cid))
        verdict = res.verdict
        blocked_by = sorted({f"{r['kind']}:{r.get('id') or r.get('field') or r.get('signature', '')}"[:80]
                             for r in res.reasons if r.get("effect") == "BLOCKED"})
    except Exception as exc:  # noqa: BLE001 - this is what we are hunting for
        verdict = f"ENGINE_CRASH {type(exc).__name__}: {exc}"[:160]
        blocked_by = []
    got = "CRASH" if verdict.startswith("ENGINE_CRASH") else (
        "BLOCK" if verdict in BLOCKING else "REVIEW" if verdict == "REVIEW_REQUIRED" else "PASS")
    if got == "CRASH":
        outcome = "ENGINE CRASH"
    elif harmful:
        outcome = {"BLOCK": "caught", "REVIEW": "caught (review)", "PASS": "MISSED"}[got]
    else:
        outcome = {"PASS": "ok", "REVIEW": "false alarm (review)", "BLOCK": "FALSE BLOCK"}[got]
    return {"id": cid, "profile": profile, "truth": "HARMFUL" if harmful else "HARMLESS",
            "truth_why": why, "verdict": verdict, "outcome": outcome, "blocked_by": blocked_by}


def run(n: int = 1000, seed: int = 2026, gate_n: int = 500, oracle_n: int = 1500) -> dict[str, Any]:
    ctx = context(gate_n, oracle_n)
    rows, t0 = [], time.perf_counter()
    for case in generate(n, seed):
        base, cand, desc = build(case)
        rows.append({**judge(case["id"], case["profile"], base, cand, ctx), "edits": desc})
    c = Counter(r["outcome"] for r in rows)
    return {"seed": seed, "gate_requests": gate_n, "oracle_requests": oracle_n,
            "seconds": round(time.perf_counter() - t0, 1), "cases": rows,
            "summary": {"cases": len(rows), "harmful": sum(r["truth"] == "HARMFUL" for r in rows),
                        "harmless": sum(r["truth"] == "HARMLESS" for r in rows), **dict(c)}}


def render_md(rep: dict[str, Any]) -> str:
    s = rep["summary"]
    h, hl = s["harmful"], s["harmless"]
    caught, rev, miss = s.get("caught", 0), s.get("caught (review)", 0), s.get("MISSED", 0)
    ok, frev, fblk, crash = s.get("ok", 0), s.get("false alarm (review)", 0), s.get("FALSE BLOCK", 0), s.get("ENGINE CRASH", 0)
    out = ["# 1,000 generated scenarios (MEASURED on SIMULATED traffic)", "",
           f"Seed {rep['seed']}. Each scenario is 1-4 random config edits. Kasauti sees {rep['gate_requests']} requests; "
           f"ground truth is an independent business-rule oracle on {rep['oracle_requests']} different requests. "
           f"Generated after the stress-suite fixes and not used for tuning. Run time {rep['seconds']} s.", "",
           "Reproduce: `python -m bench.fuzz1000`.", "",
           "| | Count |", "|---|---|",
           f"| Scenarios | {s['cases']} |",
           f"| Harmful (by oracle) | {h} |",
           f"| Harmful blocked | **{caught}** |",
           f"| Harmful sent to review | {rev} |",
           f"| **Harmful missed** | **{miss}** |",
           f"| Harmless (by oracle) | {hl} |",
           f"| Harmless passed | {ok} |",
           f"| Harmless sent to review | {frev} |",
           f"| **Harmless wrongly blocked** | **{fblk}** |",
           f"| **Engine crashes** | **{crash}** |", "",
           "## Misses and false blocks (all of them)", ""]
    bad = [r for r in rep["cases"] if r["outcome"] in ("MISSED", "FALSE BLOCK", "ENGINE CRASH")]
    out += [f"- **{r['id']}** ({r['profile']}) {'; '.join(r['edits'])}: {r['outcome']}, Kasauti {r['verdict']}; oracle: {r['truth_why']}"
            for r in bad] or ["None."]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.fuzz1000")
    ap.add_argument("-n", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args(argv)
    rep = run(a.n, a.seed)
    md = render_md(rep)
    if a.n >= 1000:
        (DOCS / "fuzz1000.json").write_text(json.dumps(rep, indent=1, default=str) + "\n", encoding="utf-8")
        (DOCS / "fuzz1000.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
