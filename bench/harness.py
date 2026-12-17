"""Benchmark harness (§14): mutations, ground truth, baselines, ablations, seeds. Runs locally.

Ground truth comes from an oracle that replays a *larger, different* traffic
set (seed 777, 3,000 requests) and checks crashes and the contract's
invariants. The gates under test see only the 200-request benchmark corpus.
Honest caveat, printed in the report: the oracle uses the same invariants as
the contract, so this measures replay coverage and decision logic, not
whether the contract itself is right.

Baselines:
  B0  no gate (everything passes)
  B1  JSON Schema written from the service spec (types, ranges, enums)
  B2  developer unit tests written from the spec only, frozen (bench/b2_unit_tests.py)
  B3  historical invariants mined from 8 benign versions (bench/baselines.py), no replay
  B4  replay, crashes only (no semantic comparison, no contracts)
  B5  alarm-based rollback: 20%/min rollout, error-rate alarm (SIMULATED, bench/baselines.py)
  B6  full Kasauti verify

Component baselines C1-C6 live in bench/components.py; ablations of B6 below.

    python -m bench.harness            # full suite: 70+70 mutations, 10 seeds, writes docs/bench.{md,json}
    python -m bench.harness --quick    # small, fast smoke run (used by tests), writes nothing
"""

from __future__ import annotations

import argparse
import copy
import dataclasses
import json
import math
import random
import statistics
import time
from collections.abc import Callable
from typing import Any

from bench.b2_unit_tests import b2_unit_tests
from bench.baselines import Oracle, make_b3, rollout
from demo.chillar_pay import data
from demo.scenarios_local import n1_input
from kasauti.compare.contract import Contract
from kasauti.verify.engine import Result, verify
from kasauti.verify.local_replay import run_one, snapshot

# --------------------------------------------------------------------------- mutations

def _cats(cfg):
    return cfg["categories"]


def bad_mutations(rng: random.Random, base: dict[str, Any], n: int) -> list[tuple[str, dict[str, Any]]]:
    out = []
    names = list(_cats(base))
    kinds = ["velocity_zero_inherit", "fallback_inherit_low_limit", "decline_threshold_unit_slip",
             "step_up_threshold_loosen", "category_removed", "fallback_empty", "default_decision_flip"]
    for i in range(n):
        cfg, kind, c = copy.deepcopy(base), kinds[i % len(kinds)], rng.choice(names)
        rule = cfg["device_rules"]["new_device"]
        if kind == "velocity_zero_inherit":
            rule["velocity_limit_per_hour"], rule["fallback"] = 0, "inherit"
        elif kind == "fallback_inherit_low_limit":
            rule["fallback"], rule["velocity_limit_per_hour"] = "inherit", rng.choice([0, 30, 50])
        elif kind == "decline_threshold_unit_slip":
            _cats(cfg)[c]["decline_threshold"] *= 100
            _cats(cfg)[c]["step_up_threshold"] *= 100
        elif kind == "step_up_threshold_loosen":
            for cc in rng.sample(names, 20):
                _cats(cfg)[cc]["step_up_threshold"] += 0.4
                _cats(cfg)[cc]["decline_threshold"] += 0.4
        elif kind == "category_removed":
            del _cats(cfg)["5411"]
        elif kind == "fallback_empty":
            rule["fallback"], rule["velocity_limit_per_hour"] = "", 0
        elif kind == "default_decision_flip":
            rule["fallback"] = "inherit"
            for cc in rng.sample(names, 10):
                _cats(cfg)[cc]["default_decision"] = "APPROVE"
            rule["velocity_limit_per_hour"] = 0
        out.append((kind, cfg))
    return out


def benign_mutations(rng: random.Random, base: dict[str, Any], n: int) -> list[tuple[str, dict[str, Any]]]:
    out = []
    names = list(_cats(base))
    kinds = ["tighten_step_up", "small_decline_shift", "stricter_velocity", "add_category", "base_risk_note"]
    for i in range(n):
        cfg, kind = copy.deepcopy(base), kinds[i % len(kinds)]
        if kind == "tighten_step_up":
            for c in rng.sample(names, 10):
                _cats(cfg)[c]["step_up_threshold"] = round(_cats(cfg)[c]["step_up_threshold"] - rng.uniform(0.001, 0.01), 3)
        elif kind == "small_decline_shift":
            for c in rng.sample(names, 5):
                _cats(cfg)[c]["decline_threshold"] = round(_cats(cfg)[c]["decline_threshold"] + rng.choice([-0.003, 0.003]), 3)
        elif kind == "stricter_velocity":
            cfg["device_rules"]["new_device"]["velocity_limit_per_hour"] = rng.choice([4, 5])
        elif kind == "add_category":
            _cats(cfg)[str(9000 + i)] = {"base_risk": 0.1, "step_up_threshold": 0.45, "decline_threshold": 0.7,
                                         "default_decision": "APPROVE"}
        elif kind == "base_risk_note":
            cfg.setdefault("notes", {})[f"n{i}"] = "refresh " + str(i)
        out.append((kind, cfg))
    return out

# --------------------------------------------------------------------------- gates

SCHEMA = {
    "velocity_limit_per_hour": lambda v: isinstance(v, int) and v >= 0,
    "fallback": lambda v: v in ("step_up", "inherit"),
    "threshold": lambda v: isinstance(v, (int, float)) and 0 <= v <= 1,
    "default_decision": lambda v: v in ("APPROVE", "STEP_UP", "DECLINE"),
}


def b1_schema(cfg: dict[str, Any]) -> bool:
    """True = blocked."""
    rule = cfg["device_rules"]["new_device"]
    if not SCHEMA["velocity_limit_per_hour"](rule["velocity_limit_per_hour"]) or not SCHEMA["fallback"](rule["fallback"]):
        return True
    for c in _cats(cfg).values():
        if not (SCHEMA["threshold"](c["step_up_threshold"]) and SCHEMA["threshold"](c["decline_threshold"])
                and SCHEMA["default_decision"](c["default_decision"])):
            return True
    return False


def _compare_candidates(corpus: list[dict[str, Any]], contract: Contract | None = None
                        ) -> Callable[[dict[str, Any]], Result]:
    base = dataclasses.replace(n1_input(n=0), corpus=corpus, change_request=None, noise_runs=False)
    if contract is not None:
        base = dataclasses.replace(base, contract=contract)
    baseline = snapshot(base.profile, base.baseline, base.baseline_version)
    cached = [run_one(base.handler, request, baseline) for request in corpus]

    def compare(cfg):
        return verify(dataclasses.replace(base, candidate=cfg), baseline_replays=cached)

    return compare


def make_gates(corpus: list[dict[str, Any]]) -> dict[str, Callable[[dict[str, Any]], bool]]:
    """The pre-deploy gates as plain functions (B5 is a rollout model, see bench.baselines.rollout)."""
    compare = _compare_candidates(corpus)
    return {
        "B0 no gate": lambda cfg: False,
        "B1 JSON Schema": b1_schema,
        "B2 unit tests (spec only)": b2_unit_tests,
        "B3 historical invariants": make_b3(data.risk_features_v42()),
        "B4 replay, crashes only": lambda cfg: any(r["kind"] == "crash" for r in compare(cfg).reasons),
        "B6 Kasauti": lambda cfg: compare(cfg).verdict in ("BLOCKED", "INCONCLUSIVE"),
    }


def oracle(cfg: dict[str, Any], traffic: list[dict[str, Any]]) -> bool:
    return any(r["kind"] in ("crash", "contract") for r in _compare_candidates(traffic)(cfg).reasons)


# --------------------------------------------------------------------------- stats

def _beta_ppf(q: float, a: float, b: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if _betainc(a, b, mid) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta via continued fraction (Numerical Recipes)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lbeta) * _cf(a, b, x) / a
    return 1 - math.exp(lbeta) * _cf(b, a, 1 - x) / b


def _cf(a, b, x):
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > 1e-30 else 1e-30)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > 1e-30 else 1e-30)
        c = 1 + aa / c if abs(1 + aa / c) > 1e-30 else 1e-30
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > 1e-30 else 1e-30)
        c = 1 + aa / c if abs(1 + aa / c) > 1e-30 else 1e-30
        de = d * c
        h *= de
        if abs(de - 1) < 1e-12:
            break
    return h


def clopper_pearson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    lo = 0.0 if k == 0 else _beta_ppf(0.025, k, n - k + 1)
    hi = 1.0 if k == n else _beta_ppf(0.975, k + 1, n - k)
    return lo, hi


def upper_one_sided(k: int, n: int) -> float:
    return 1.0 if k == n else _beta_ppf(0.95, k + 1, n - k)

# --------------------------------------------------------------------------- run

GATE_NAMES = ("B0 no gate", "B1 JSON Schema", "B2 unit tests (spec only)", "B3 historical invariants",
              "B4 replay, crashes only", "B5 alarm rollback", "B6 Kasauti")
ALARM_GATE = "B5 alarm rollback"
ABLATION_NAMES = ("B6 full", "B6 minus semantic comparators (crash + invariants only)",
                  "B6 minus contracts/invariants (comparators only)", "B6 minus permitted changes")
NOISE_RATE = 0.01
QUICK = {"n": 7, "seeds": 2, "corpus_n": 100, "oracle_n": 600}


def ablated_contracts(contract: Contract) -> dict[str, Contract]:
    return {
        ABLATION_NAMES[1]: dataclasses.replace(contract, fields=[]),
        ABLATION_NAMES[2]: dataclasses.replace(contract, invariants=[]),
        ABLATION_NAMES[3]: dataclasses.replace(contract, permissions=[]),
    }


def _blocks(res: Result) -> bool:
    return res.verdict in ("BLOCKED", "INCONCLUSIVE")


def noisy_handler(rate: float, seed: int) -> Callable[..., dict[str, Any]]:
    """score_payment with a flaky downgrade: with probability `rate` a STEP_UP comes back APPROVE
    and a DECLINE comes back STEP_UP (say, a timed-out model call falling back). SIMULATED."""
    from demo.chillar_pay import score_payment
    rng = random.Random(seed)
    down = {"DECLINE": "STEP_UP", "STEP_UP": "APPROVE"}

    def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
        resp = score_payment.handler(event, context)
        decision = resp["body"]["decision"]
        if decision in down and rng.random() < rate:
            return {**resp, "body": {**resp["body"], "decision": down[decision]}}
        return resp

    return handler


def _summarise(labelled: list[dict[str, Any]], names: tuple[str, ...], exposure: bool) -> dict[str, Any]:
    harmful = [x for x in labelled if x["harmful"]]
    harmless = [x for x in labelled if not x["harmful"]]
    out = {}
    for name in names:
        caught = sum(x["gates"][name] for x in harmful)
        false_blocks = sum(x["gates"][name] for x in harmless)
        lo, hi = clopper_pearson(caught, len(harmful))
        g: dict[str, Any] = {
            "recall": caught / max(len(harmful), 1), "recall_ci95": [lo, hi], "caught": caught,
            "false_blocks": false_blocks, "false_block_upper95": upper_one_sided(false_blocks, len(harmless)),
        }
        per_kind: dict[str, list[int]] = {}
        for x in harmful:
            per_kind.setdefault(x["kind"], [0, 0])
            per_kind[x["kind"]][1] += 1
            per_kind[x["kind"]][0] += x["gates"][name]
        g["per_kind"] = {k: f"{a}/{b}" for k, (a, b) in sorted(per_kind.items())}
        fb: dict[str, int] = {}
        for x in harmless:
            if x["gates"][name]:
                key = f"{x['kind']} (intended {x['intended']})"
                fb[key] = fb.get(key, 0) + 1
        g["false_block_kinds"] = fb
        if exposure:
            # SIMULATED wrong decisions served when each gate is used alone: a change the gate
            # passes rolls out at 20%/min with no alarm; B5 is the rollout with the alarm.
            g["wrong_served"] = sum(x["b5"]["wrong_served"] if name == ALARM_GATE else
                                    (0 if x["gates"][name] else x["wrong_no_alarm"]) for x in harmful)
        out[name] = g
    return out


def run(n_bad: int = 70, n_benign: int = 70, seed: int = 0, corpus_n: int = 200, oracle_n: int = 3000, *,
        ablations: bool = False, oracle: Oracle | None = None) -> dict[str, Any]:
    t0 = time.perf_counter()
    rng = random.Random(seed)
    base = data.risk_features_v42()
    corpus = data.traffic(corpus_n, seed=500 + seed)
    oracle = oracle or Oracle(data.traffic(oracle_n, seed=777))
    cases = [("bad", k, c) for k, c in bad_mutations(rng, base, n_bad)] + \
            [("benign", k, c) for k, c in benign_mutations(rng, base, n_benign)]
    compare = _compare_candidates(corpus)
    b3 = make_b3(base)
    variants = {name: _compare_candidates(corpus, c) for name, c in ablated_contracts(oracle.contract).items()} \
        if ablations else {}
    labelled = []
    for intended, kind, cfg in cases:
        flags = oracle.flags(cfg)
        harmful = any(crash or wrong for crash, wrong in flags)
        verdict = compare(cfg)
        b5 = rollout(flags)
        gates = {
            "B0 no gate": False,
            "B1 JSON Schema": b1_schema(cfg),
            "B2 unit tests (spec only)": b2_unit_tests(cfg),
            "B3 historical invariants": b3(cfg),
            "B4 replay, crashes only": any(reason["kind"] == "crash" for reason in verdict.reasons),
            ALARM_GATE: b5["alarm_fired"],
            "B6 Kasauti": _blocks(verdict),
        }
        abl = {ABLATION_NAMES[0]: gates["B6 Kasauti"], **{n: _blocks(v(cfg)) for n, v in variants.items()}}
        labelled.append({"intended": intended, "kind": kind, "harmful": harmful, "gates": gates, "ablations": abl,
                         "b5": b5, "wrong_no_alarm": rollout(flags, alarm=False)["wrong_served"], "cfg": cfg})
    harmful_n = sum(x["harmful"] for x in labelled)
    out: dict[str, Any] = {"seed": seed, "corpus_n": corpus_n, "oracle_n": oracle_n, "n_bad": n_bad,
                           "n_benign": n_benign, "harmful": harmful_n, "harmless": len(labelled) - harmful_n,
                           "mislabelled_intent": sum(1 for x in labelled if (x["intended"] == "bad") != x["harmful"]),
                           "intended_bad_but_harmless": sorted({x["kind"] for x in labelled
                                                                if x["intended"] == "bad" and not x["harmful"]}),
                           "gates": _summarise(labelled, GATE_NAMES, exposure=True)}
    out["b5_by_kind"] = _b5_by_kind(labelled)
    if ablations:
        out["ablations"] = _summarise([{**x, "gates": x["ablations"]} for x in labelled], ABLATION_NAMES, False)
        out["noise_ablation"] = noise_ablation(labelled, corpus)
    out["seconds"] = round(time.perf_counter() - t0, 1)
    return out


def _b5_by_kind(labelled: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    by: dict[str, dict[str, int]] = {}
    for x in labelled:
        if not x["harmful"]:
            continue
        k = by.setdefault(x["kind"], {"changes": 0, "alarm_fired": 0, "wrong_served": 0, "wrong_no_alarm": 0,
                                      "crashes_served": 0})
        k["changes"] += 1
        k["alarm_fired"] += x["b5"]["alarm_fired"]
        k["wrong_served"] += x["b5"]["wrong_served"]
        k["crashes_served"] += x["b5"]["crashes_served"]
        k["wrong_no_alarm"] += x["wrong_no_alarm"]
    return dict(sorted(by.items()))


def noise_ablation(labelled: list[dict[str, Any]], corpus: list[dict[str, Any]]) -> dict[str, Any]:
    """B6 with and without noise control against a flaky service (decision downgrade at NOISE_RATE)."""
    base = dataclasses.replace(n1_input(n=0), corpus=corpus, change_request=None)
    rows = {"with noise control": [], "minus noise control": []}
    for i, x in enumerate(labelled):
        for name, noise in (("with noise control", True), ("minus noise control", False)):
            res = verify(dataclasses.replace(base, candidate=x["cfg"], noise_runs=noise,
                                             handler=noisy_handler(NOISE_RATE, seed=10_000 + i)))
            rows[name].append((x["harmful"], res.verdict))
    out = {}
    for name, rs in rows.items():
        harmful = [v for h, v in rs if h]
        harmless = [v for h, v in rs if not h]
        caught = sum(v in ("BLOCKED", "INCONCLUSIVE") for v in harmful)
        out[name] = {"caught": caught, "harmful": len(harmful), "recall": caught / max(len(harmful), 1),
                     "recall_ci95": list(clopper_pearson(caught, len(harmful))),
                     "harmful_blocked": sum(v == "BLOCKED" for v in harmful),
                     "false_blocked": sum(v == "BLOCKED" for v in harmless),
                     "harmless_inconclusive": sum(v == "INCONCLUSIVE" for v in harmless),
                     "harmless_passed": sum(v in ("PASS", "REVIEW_REQUIRED") for v in harmless),
                     "harmless": len(harmless)}
    return out


def seed_summary(runs: list[dict[str, Any]]) -> dict[str, Any]:
    out = {}
    for name in GATE_NAMES:
        recalls = [r["gates"][name]["recall"] for r in runs]
        caught = sum(r["gates"][name]["caught"] for r in runs)
        harmful = sum(r["harmful"] for r in runs)
        fb = sum(r["gates"][name]["false_blocks"] for r in runs)
        harmless = sum(r["harmless"] for r in runs)
        out[name] = {"mean_recall": statistics.fmean(recalls), "min_recall": min(recalls), "max_recall": max(recalls),
                     "pooled_caught": caught, "pooled_harmful": harmful,
                     "pooled_ci95": list(clopper_pearson(caught, harmful)),
                     "pooled_false_blocks": fb, "pooled_harmless": harmless,
                     "false_block_upper95": upper_one_sided(fb, harmless)}
    return out


def run_suite(n: int = 70, *, seeds: int = 10, quick: bool = False, components: bool = True) -> dict[str, Any]:
    if n <= 0 or seeds <= 0:
        raise ValueError("Benchmark mutation counts and seeds must be positive")
    started = time.perf_counter()
    sizes = {"corpus_n": QUICK["corpus_n"], "oracle_n": QUICK["oracle_n"]} if quick else {}
    oracle = Oracle(data.traffic(sizes.get("oracle_n", 3000), seed=777))
    result = run(n_bad=n, n_benign=n, seed=0, ablations=True, oracle=oracle, **sizes)
    per_seed = [result] + [run(n_bad=n, n_benign=n, seed=s, oracle=oracle, **sizes) for s in range(1, seeds)]
    result["per_seed"] = [{"seed": r["seed"], "harmful": r["harmful"], "harmless": r["harmless"],
                           "gates": {k: {"caught": g["caught"], "false_blocks": g["false_blocks"]}
                                     for k, g in r["gates"].items()}} for r in per_seed]
    result["seeds"] = seed_summary(per_seed)
    result["oracle_evaluations"] = oracle.evaluations
    if components:
        from bench.components import run_components
        result["components"] = run_components(quick=quick)
    result["quick"] = quick
    result["suite_seconds"] = round(time.perf_counter() - started, 1)
    return result

# --------------------------------------------------------------------------- report


def _pct(x: float) -> str:
    return f"{x:.0%}"


def report(r: dict[str, Any]) -> str:
    L = ["# Benchmark (local, SIMULATED traffic, MEASURED outcomes)", "",
         f"Main seed {r['seed']}: {r['n_bad']} mutations built as harmful + {r['n_benign']} built as benign. Gates see "
         f"a {r['corpus_n']}-request corpus; ground truth replays a different {r['oracle_n']}-request set. Harmful "
         f"changes (by ground truth): {r['harmful']}. Harmless: {r['harmless']}."
         + (" QUICK MODE: small sizes, numbers are not comparable to the full run." if r.get("quick") else ""), "",
         "Reproduce: `python -m bench.harness` (full suite, writes this file and `docs/bench.json`). "
         + (f"Total wall time {r['suite_seconds']} s (MEASURED)." if "suite_seconds" in r else ""), "",
         "## Main table (seed 0)", "",
         "Every number is MEASURED by replay on SIMULATED traffic, except the last column, which is SIMULATED "
         "(a modelled rollout). \"Wrong decisions served\" counts HTTP-200 responses that break a contract invariant "
         "and reach users when the gate is used alone: a change the gate passes rolls out at 20%/min over the "
         f"{r['oracle_n']}-request held traffic; for B5 the rollout stops when its error-rate alarm fires.", "",
         "| Gate | Harmful blocked (recall) | 95% CI (Clopper-Pearson) | Harmless falsely blocked | "
         "One-sided 95% upper bound | SIMULATED wrong decisions served |",
         "|---|---|---|---|---|---|"]
    for name, g in r["gates"].items():
        L.append(f"| {name} | {g['caught']}/{r['harmful']} ({_pct(g['recall'])}) | "
                 f"{_pct(g['recall_ci95'][0])} to {_pct(g['recall_ci95'][1])} | {g['false_blocks']}/{r['harmless']} | "
                 f"{g['false_block_upper95']:.1%} | {g['wrong_served']} |")
    L += ["", "For B5, \"blocked\" means the alarm fired and the rollout was rolled back; it is not a pre-deploy "
          "gate, so it never stops the first minute of traffic.", ""]

    L += ["## Per mutation kind (harmful only, seed 0)", ""]
    kinds = sorted({k for g in r["gates"].values() for k in g["per_kind"]})
    L.append("| Kind | " + " | ".join(r["gates"]) + " |")
    L.append("|---" * (len(r["gates"]) + 1) + "|")
    for k in kinds:
        L.append(f"| {k} | " + " | ".join(g["per_kind"].get(k, "-") for g in r["gates"].values()) + " |")
    L += ["", "Harmless changes that each gate blocked, by kind:", ""]
    for name, g in r["gates"].items():
        if g["false_block_kinds"]:
            L.append(f"- {name}: " + ", ".join(f"{k}: {v}" for k, v in sorted(g["false_block_kinds"].items())))

    L += ["", "## B5 alarm-based rollback in detail (SIMULATED rollout, seed 0)", "",
          "Linear rollout 20%/min (20%, 40%, ... 100% from minute 5) over the held traffic spread evenly across 10 "
          "minutes. The alarm watches the error rate (crashes only) of all invocations in each one-minute window and "
          "fires above 2%; traffic then returns to the baseline. Wrong decisions are HTTP 200, so the alarm cannot see "
          "them.", "",
          "| Kind | Harmful changes | Alarm fired | Crashes served before stop | SIMULATED wrong decisions before stop "
          "| Wrong decisions with no alarm |",
          "|---|---|---|---|---|---|"]
    for k, v in r["b5_by_kind"].items():
        L.append(f"| {k} | {v['changes']} | {v['alarm_fired']} | {v['crashes_served']} | {v['wrong_served']} | "
                 f"{v['wrong_no_alarm']} |")

    comps = r.get("components")
    if comps:
        c1, c2, c3 = comps["C1"], comps["C2"], comps["C3"]
        L += ["", "## Component baselines (SIMULATED inputs, MEASURED outcomes)", "",
              f"**C1 repair, N1 ({c1['requests']} requests, {c1['edits']} edits).** ddmin finds the failure-inducing "
              f"set {{{', '.join(c1['conflict'])}}}.", "",
              "| Repair | Reverted | Edits kept | Re-verified |", "|---|---|---|---|",
              f"| C1 remove the whole failure-inducing set (v0.3) | {len(c1['whole_set']['reverted'])} | "
              f"{c1['whole_set']['kept']} of {c1['edits']} | {c1['whole_set']['verdict']} |"]
        for o in c1["corrective"]:
            L.append(f"| Corrective repair (hitting set) | {', '.join(o['reverted'])} | {o['kept']} of {c1['edits']} "
                     f"| {o['verdict']} |")
        L += ["", f"**C2 blast radius, N17 ({c2['seeds']} seeds, {c2['production']:,} SIMULATED production requests "
              f"each; mean true rate {c2['mean_true_rate']:.2%}).**", "",
              "| Estimator | Mean signed bias | 95% interval contained the true rate |", "|---|---|---|",
              f"| C2 unweighted fraction on the targeted corpus, Wilson interval | {c2['naive_bias_pp']:+.3f} pp | "
              f"{c2['naive_coverage']} of {c2['seeds']} seeds |",
              f"| Weighted estimate (Horvitz-Thompson, stratified bootstrap) | {c2['weighted_bias_pp']:+.3f} pp | "
              f"{c2['weighted_coverage']} of {c2['seeds']} seeds |",
              "", "Bias is ESTIMATED against SIMULATED truth (every production request replayed); coverage is MEASURED.",
              "", "**C3 state and faults.**", "",
              "| Scenario | C3 single-request replay only | Kasauti |", "|---|---|---|",
              f"| N18 ledger.dedupe_window_s 600 -> 0 | {c3['N18']['single_request']} "
              f"({c3['N18']['single_request_differences']} differences) | {c3['N18']['sequences']} by sequence replay "
              f"({c3['N18']['sequences_verdict']}) |",
              f"| N19 risk_model.attempts 1 -> 3 | {c3['N19']['single_request']} "
              f"({c3['N19']['single_request_differences']} differences) | {c3['N19']['faults']} by fault plans "
              f"({c3['N19']['faults_verdict']}: {'; '.join(c3['N19']['checks'])}) |"]
        if "C4" in comps:
            L += component_report_c4_c6(comps)

    if "ablations" in r:
        L += ["", "## Ablations of B6 (seed 0, MEASURED on SIMULATED traffic)", "",
              "Each row removes one part of the contract and re-runs verify on the same corpus.", "",
              "| Variant | Harmful blocked (recall) | 95% CI | Harmless falsely blocked | One-sided 95% upper bound |",
              "|---|---|---|---|---|"]
        for name, g in r["ablations"].items():
            L.append(f"| {name} | {g['caught']}/{r['harmful']} ({_pct(g['recall'])}) | {_pct(g['recall_ci95'][0])} "
                     f"to {_pct(g['recall_ci95'][1])} | {g['false_blocks']}/{r['harmless']} | "
                     f"{g['false_block_upper95']:.1%} |")
        for name, g in r["ablations"].items():
            if g["false_block_kinds"]:
                L.append(f"- {name} falsely blocks: " + ", ".join(f"{k}: {v}" for k, v in
                                                               sorted(g["false_block_kinds"].items())))
        missed = {name: {k: v for k, v in g["per_kind"].items() if v.split("/")[0] != v.split("/")[1]}
                  for name, g in r["ablations"].items()}
        for name, m in missed.items():
            if m:
                L.append(f"- {name} misses: " + ", ".join(f"{k} (caught {v})" for k, v in m.items()))
        L += ["", "Reading: on this mutation set every harmful change breaks an invariant *and* changes a critical "
              "decision, so either layer alone keeps full recall; the semantic comparators are what produce the false "
              "blocks on changes the demo contract does not cover (see the gap note). The standing authorization "
              "(daily-refresh) is not exercised by these benign mutations on this corpus, so removing it changes "
              "nothing here; N1 is where it matters."]
        nz = r["noise_ablation"]
        L += ["", f"**Noise control.** The demo service is deterministic, and the benchmark already runs B6 with noise "
              "runs off (one cached baseline pass), so on it noise control changes nothing. To measure it, the same "
              f"cases run against a SIMULATED flaky service that downgrades a decision one step with probability "
              f"{NOISE_RATE:.0%} per call.", "",
              "| Variant | Harmful not passed (recall) | Harmful BLOCKED | Harmless falsely BLOCKED | Harmless "
              "INCONCLUSIVE | Harmless passed |", "|---|---|---|---|---|---|"]
        for name, v in nz.items():
            L.append(f"| B6 {name} | {v['caught']}/{v['harmful']} ({_pct(v['recall'])}) | {v['harmful_blocked']} | "
                     f"{v['false_blocked']}/{v['harmless']} | {v['harmless_inconclusive']} | {v['harmless_passed']} |")
        L += ["", "INCONCLUSIVE asks for more evidence rather than claiming a confirmed regression; the main table "
              "counts it as not passed."]

    if "seeds" in r:
        L += ["", f"## Seeds ({len(r['per_seed'])} seeds, {r['n_bad']}+{r['n_benign']} mutations each; MEASURED on "
              "SIMULATED traffic)", "",
              f"Seed s changes the mutation draws and the {r['corpus_n']}-request corpus (seed 500+s); the held ground-truth traffic "
              "is the same for every seed.", "",
              "| Gate | Mean recall | Min to max | Pooled harmful blocked | Pooled 95% CI (Clopper-Pearson) | "
              "Pooled false blocks | One-sided 95% upper bound |", "|---|---|---|---|---|---|---|"]
        for name, s in r["seeds"].items():
            L.append(f"| {name} | {_pct(s['mean_recall'])} | {_pct(s['min_recall'])} to {_pct(s['max_recall'])} | "
                     f"{s['pooled_caught']}/{s['pooled_harmful']} | {s['pooled_ci95'][0]:.1%} to "
                     f"{s['pooled_ci95'][1]:.1%} | {s['pooled_false_blocks']}/{s['pooled_harmless']} | "
                     f"{s['false_block_upper95']:.1%} |")
        L += ["", "Pooling treats mutations from different seeds as independent; several mutation kinds are identical "
              "across seeds, so the pooled interval is narrower than the evidence really supports.", "",
              "| Seed | Harmful | Harmless | " + " | ".join(n.split(" ")[0] + " caught / false" for n in GATE_NAMES) + " |",
              "|---" * (3 + len(GATE_NAMES)) + "|"]
        for s in r["per_seed"]:
            L.append(f"| {s['seed']} | {s['harmful']} | {s['harmless']} | " + " | ".join(
                f"{s['gates'][n]['caught']} / {s['gates'][n]['false_blocks']}" for n in GATE_NAMES) + " |")

    L += ["", "## Caveats", "",
          "- Ground truth uses the contract's own invariants, so this measures replay coverage and decision logic, not "
          "whether the contract is right. These are development-set results; the held-out set is reported separately.",
          f"- Gap found: these mutations were intended as harmful but break no invariant in the demo contract, so the "
          f"ground truth counts them as harmless: {', '.join(r['intended_bad_but_harmless']) or 'none'}. The contract "
          "doesn't constrain known-device decisions; a real owner would add an invariant.",
          "- B2's assertions were written from the service spec and frozen; they were not tuned to the mutations.",
          "- B3 mines its rules from benign versions made by the same generator as the benign test mutations, which "
          "favours B3 on false blocks; its rules also flag any never-seen value, so a legitimate new value (a new "
          "fallback mode) is blocked too.",
          "- B5 is a model of a rollout (even traffic, 1-minute alarm windows, instant rollback), not a measurement of "
          "a real deployment.",
          "- All traffic, configs and services are SIMULATED (Chillar Pay is fictional)."]
    return "\n".join(L) + "\n"


def component_report_c4_c6(comps: dict[str, Any]) -> list[str]:
    c4, c5, c6 = comps["C4"], comps["C5"], comps["C6"]
    arms = list(c4["duplicates"])
    L = ["", "**C4 deploy path under ambiguous responses, N26.** Both arms run against the same fake AppConfig with "
         "Stage 2 detached, so only the deploy path differs (Stage 2's single-use broker intent is a separate, later "
         "defence).", "",
         "| Injected fault | " + " | ".join(f"{a}: v43 deployments (final state)" for a in arms) + " |",
         "|---" * (1 + len(arms)) + "|"]
    for case, row in c4["cases"].items():
        L.append(f"| {case} | " + " | ".join(f"{row[a]['deployments_of_v43']} ({row[a]['final_state']})"
                                             for a in arms) + " |")
    L += ["", "Duplicate deployments: " + "; ".join(f"{a}: {n}" for a, n in c4["duplicates"].items()) + ". When "
          "another deployment lands during the ambiguity, the v0.3 retry deploys on top of it without re-planning; "
          "the broker marks the action SUPERSEDED.",
          "", f"**C5 recovery verification, N25 ({c5['seeds']} seeds per cell, SIMULATED post-rollback traffic, one "
          "10-minute window).** Each request still fails with a residual rate; 0 means truly recovered. v0.3 calls it "
          "recovered when the error metric sits at baseline (0) for 10 minutes; Kasauti also needs enough clean "
          f"requests per affected class (N25 itself: v0.3 {c5['n25']['v03']}, Kasauti {c5['n25']['kasauti']}, "
          f"{c5['n25']['message']}).", "",
          "| Requests in window | Residual failure rate | Cases | v0.3 VERIFIED | Kasauti VERIFIED |",
          "|---|---|---|---|---|"]
    for r in c5["rows"]:
        L.append(f"| {r['requests']} | {r['residual_rate']:.0%} | {r['cases']} | {r['v03_verified']} | "
                 f"{r['kasauti_verified']} |")
    nr, rc = c5["not_recovered"], c5["recovered"]
    L += ["", f"Not recovered (residual rate > 0): v0.3 wrongly marked {nr['v03_wrongly_verified']} of {nr['cases']} "
          f"VERIFIED, Kasauti {nr['kasauti_wrongly_verified']} of {nr['cases']}. The cost: of {rc['cases']} truly "
          f"recovered cases Kasauti verified {rc['kasauti_verified']} (the rest stay RECOVERY_UNVERIFIED until "
          f"enough traffic arrives), v0.3 {rc['v03_verified']}.",
          "", f"**C6 generated counterexamples, N14 and a benign set ({c6['harmful']} harmful and {c6['benign']} "
          "benign access-policy changes, SIMULATED).** v0.3 never blocks on generated evidence; Kasauti blocks "
          "only when all four conditions hold (valid input, reliable execution, reproducible, hard contract).", "",
          "| Change | Harmful | Recorded traffic | Generated | C6 blocks | Kasauti blocks |", "|---|---|---|---|---|---|"]
    for r in c6["rows"]:
        L.append(f"| {r['change']} | {'yes' if r['harmful'] else 'no'} | {r['recorded_verdict']} | "
                 f"{r['generated_verdict']} | {'yes' if r['c6_blocks'] else 'no'} | "
                 f"{'yes' if r['kasauti_blocks'] else 'no'} |")
    L += ["", f"Harmful changes passed: C6 {c6['c6_harmful_passed']} of {c6['harmful']}, Kasauti "
          f"{c6['kasauti_harmful_passed']} of {c6['harmful']}. Benign changes blocked: C6 {c6['c6_benign_blocked']} "
          f"of {c6['benign']}, Kasauti {c6['kasauti_benign_blocked']} of {c6['benign']}; a benign block here comes "
          "from recorded traffic (a critical decision changed with no permitted change declared), not from generated "
          "evidence, so it is the same in both arms."]
    return L


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mutations_per_group", nargs="?", type=int, default=None)
    parser.add_argument("--seeds", type=int, default=None)
    parser.add_argument("--quick", action="store_true", help="small sizes for a fast smoke run; writes nothing")
    parser.add_argument("--all-seeds", action="store_true", help="kept for compatibility; the suite always runs seeds")
    parser.add_argument("--out", default=None, help="directory for bench.md / bench.json (default docs/, not in --quick)")
    options = parser.parse_args()
    n = options.mutations_per_group or (QUICK["n"] if options.quick else 70)
    seeds = options.seeds or (QUICK["seeds"] if options.quick else 10)
    res = run_suite(n, seeds=seeds, quick=options.quick)
    text = report(res)
    print(text)
    out = options.out or (None if options.quick else "docs")
    if out:
        with open(f"{out}/bench.md", "w", encoding="utf-8") as f:
            f.write(text)
        with open(f"{out}/bench.json", "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2)
