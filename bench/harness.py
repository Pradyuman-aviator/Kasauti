"""Benchmark harness (§14): mutations, ground truth, baselines, intervals. Runs locally.

Ground truth comes from an oracle that replays a *larger, different* traffic
set (seed 777, 3,000 requests) and checks crashes and the contract's
invariants. The gates under test see only the 200-request benchmark corpus.
Honest caveat, printed in the report: the oracle uses the same invariants as
the contract, so this measures replay coverage and decision logic, not
whether the contract itself is right.

Baselines:
  B0  no gate (everything passes)
  B1  JSON Schema written from the service spec (types, ranges, enums)
  B4  replay, crashes only (no semantic comparison, no contracts)
  B6  full Kasauti verify
"""

from __future__ import annotations

import argparse
import copy
import dataclasses
import json
import math
import random
import time
from collections.abc import Callable
from collections.abc import Callable
from typing import Any

from demo.chillar_pay import data
from demo.scenarios_local import n1_input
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


def _compare_candidates(corpus: list[dict[str, Any]]) -> Callable[[dict[str, Any]], Result]:
    base = dataclasses.replace(n1_input(n=0), corpus=corpus, change_request=None, noise_runs=False)
    baseline = snapshot(base.profile, base.baseline, base.baseline_version)
    cached = [run_one(base.handler, request, baseline) for request in corpus]

    def compare(cfg):
        return verify(dataclasses.replace(base, candidate=cfg), baseline_replays=cached)

    return compare


def make_gates(corpus: list[dict[str, Any]]) -> dict[str, Callable[[dict[str, Any]], bool]]:
    compare = _compare_candidates(corpus)
    return {
        "B0 no gate": lambda cfg: False,
        "B1 JSON Schema": b1_schema,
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

def run(n_bad: int = 70, n_benign: int = 70, seed: int = 0, corpus_n: int = 200, oracle_n: int = 3000) -> dict[str, Any]:
    t0 = time.perf_counter()
    rng = random.Random(seed)
    base = data.risk_features_v42()
    corpus = data.traffic(corpus_n, seed=500 + seed)
    held = data.traffic(oracle_n, seed=777)
    cases = [("bad", k, c) for k, c in bad_mutations(rng, base, n_bad)] + \
            [("benign", k, c) for k, c in benign_mutations(rng, base, n_benign)]
    oracle = _compare_candidates(held)
    compare = _compare_candidates(corpus)
    gate_names = ("B0 no gate", "B1 JSON Schema", "B4 replay, crashes only", "B6 Kasauti")
    labelled = []
    for intended, kind, cfg in cases:
        harmful = any(reason["kind"] in ("crash", "contract") for reason in oracle(cfg).reasons)
        verdict = compare(cfg)
        gates = (False, b1_schema(cfg), any(reason["kind"] == "crash" for reason in verdict.reasons),
                 verdict.verdict in ("BLOCKED", "INCONCLUSIVE"))
        labelled.append((intended, kind, gates, harmful))
    harmful = [x for x in labelled if x[3]]
    harmless = [x for x in labelled if not x[3]]
    out: dict[str, Any] = {"seed": seed, "corpus_n": corpus_n, "oracle_n": oracle_n,
                           "harmful": len(harmful), "harmless": len(harmless),
                           "mislabelled_intent": sum(1 for i, _, _, h in labelled if (i == "bad") != h),
                           "intended_bad_but_harmless": sorted({k for i, k, _, h in labelled if i == "bad" and not h}),
                           "gates": {}}
    for index, name in enumerate(gate_names):
        caught = sum(gates[index] for _, _, gates, _ in harmful)
        false_blocks = sum(gates[index] for _, _, gates, _ in harmless)
        lo, hi = clopper_pearson(caught, len(harmful))
        out["gates"][name] = {
            "recall": caught / max(len(harmful), 1), "recall_ci95": [lo, hi], "caught": caught,
            "false_blocks": false_blocks, "false_block_upper95": upper_one_sided(false_blocks, len(harmless)),
        }
        per_kind: dict[str, list[int]] = {}
        for _, kind, gates, _ in harmful:
            per_kind.setdefault(kind, [0, 0])
            per_kind[kind][1] += 1
            per_kind[kind][0] += gates[index]
        out["gates"][name]["per_kind"] = {k: f"{a}/{b}" for k, (a, b) in per_kind.items()}
        fb: dict[str, int] = {}
        for intended, kind, gates, _ in harmless:
            if gates[index]:
                fb[f"{kind} (intended {intended})"] = fb.get(f"{kind} (intended {intended})", 0) + 1
        out["gates"][name]["false_block_kinds"] = fb
    out["seconds"] = round(time.perf_counter() - t0, 1)
    return out


def report(r: dict[str, Any]) -> str:
    lines = ["# Benchmark (local, SIMULATED traffic)", "",
             f"Seed {r['seed']}. Gates see a {r['corpus_n']}-request corpus; ground truth replays a different "
             f"{r['oracle_n']}-request set. Harmful changes: {r['harmful']}. Harmless: {r['harmless']}. "
             f"Generated in {r['seconds']} s.", "",
             "Caveat: ground truth uses the contract's own invariants, so this measures replay coverage and decision "
             "logic, not whether the contract is right. These are development-set results; the held-out set is "
             "reported separately.", "",
             f"Gap found: these mutations were intended as harmful but break no invariant in the demo contract, so the "
             f"ground truth counts them as harmless: {', '.join(r['intended_bad_but_harmless']) or 'none'}. "
             "The contract doesn't constrain known-device decisions; a real owner would add an invariant.", "",
             "| Gate | Harmful blocked (recall) | 95% CI (Clopper-Pearson) | Harmless falsely blocked | One-sided 95% upper bound |",
             "|---|---|---|---|---|"]
    for name, g in r["gates"].items():
        lines.append(f"| {name} | {g['caught']}/{r['harmful']} ({g['recall']:.0%}) | "
                     f"{g['recall_ci95'][0]:.0%} to {g['recall_ci95'][1]:.0%} | {g['false_blocks']}/{r['harmless']} | "
                     f"{g['false_block_upper95']:.1%} |")
    lines += ["", "Per mutation kind (harmful only):", ""]
    kinds = sorted({k for g in r["gates"].values() for k in g["per_kind"]})
    lines.append("| Kind | " + " | ".join(r["gates"]) + " |")
    lines.append("|---" * (len(r["gates"]) + 1) + "|")
    for k in kinds:
        lines.append(f"| {k} | " + " | ".join(g["per_kind"].get(k, "-") for g in r["gates"].values()) + " |")
    lines += ["", "Harmless changes that each gate blocked, by kind:", ""]
    for name, g in r["gates"].items():
        if g["false_block_kinds"]:
            lines.append(f"- {name}: " + ", ".join(f"{k}: {v}" for k, v in sorted(g["false_block_kinds"].items())))
    if "seed_subset" in r:
        lines.extend(["", "## Ten-seed subset (SIMULATED inputs, MEASURED outcomes)", "",
                      "| Seed | Harmful | Harmless | B6 caught | B6 false blocks |",
                      "|---|---|---|---|---|"])
        for sample in r["seed_subset"]:
            full_gate = sample["gates"]["B6 Kasauti"]
            lines.append(f"| {sample['seed']} | {sample['harmful']} | {sample['harmless']} | "
                         f"{full_gate['caught']} | {full_gate['false_blocks']} |")
        lines.extend(["", f"Total benchmark wall time: {r['suite_seconds']} s (MEASURED)."])
    return "\n".join(lines) + "\n"


def run_suite(n: int, *, subset_n: int = 7) -> dict[str, Any]:
    if n <= 0 or subset_n <= 0:
        raise ValueError("Benchmark mutation counts must be positive")
    started = time.perf_counter()
    result = run(n_bad=n, n_benign=n)
    result["seed_subset"] = [run(n_bad=subset_n, n_benign=subset_n, seed=seed) for seed in range(10)]
    result["suite_seconds"] = round(time.perf_counter() - started, 1)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mutations_per_group", nargs="?", type=int, default=70)
    parser.add_argument("--all-seeds", action="store_true")
    options = parser.parse_args()
    n = options.mutations_per_group
    res = run_suite(n) if options.all_seeds else run(n_bad=n, n_benign=n)
    text = report(res)
    print(text)
    with open("docs/bench.md", "w", encoding="utf-8") as f:
        f.write(text)
    with open("docs/bench.json", "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
