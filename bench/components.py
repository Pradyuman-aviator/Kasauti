"""Component baselines (§14): each design choice against the simpler thing it replaced.

C1  repair by removing the whole failure-inducing set (v0.3) vs corrective repair (N1)
C2  unweighted fraction with a Wilson interval vs the weighted estimate (N17)
C3  single-request replay only vs sequences / fault plans (N18, N19)

All inputs are SIMULATED; outcomes are MEASURED on them.
"""

from __future__ import annotations

import dataclasses
import math
import statistics
from typing import Any

from demo import n17_sampling, state_scenarios
from demo.scenarios_local import n1_input
from kasauti.diff.units import apply_units, diff
from kasauti.repair.search import repair
from kasauti.sequences.replay import run_with_faults
from kasauti.verify.engine import verify


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def c1_repair(n: int = 2000) -> dict[str, Any]:
    inp = n1_input(n=n)
    units = diff(inp.baseline, inp.candidate)
    rep = repair(inp)
    conflict = set(rep.conflicts[0]) if rep.conflicts else set()
    whole = apply_units(inp.baseline, [u for u in units if u.id not in conflict])
    whole_res = verify(dataclasses.replace(inp, candidate=whole, candidate_version="43-whole-set-removed"))
    return {
        "requests": n, "edits": len(units), "conflict": sorted(conflict),
        "whole_set": {"reverted": sorted(conflict), "kept": len(units) - len(conflict), "verdict": whole_res.verdict},
        "corrective": [{"reverted": o.revert, "kept": o.kept, "verdict": o.verdict} for o in rep.options],
        "tests_run": rep.tests_run,
    }


def c2_sampling(seeds: int = 10, production: int = 20000) -> dict[str, Any]:
    runs = []
    for seed in range(seeds):
        r = n17_sampling.run(seed, production=production)
        k = round(r["naive_fraction"] * r["discovery_size"])
        lo, hi = wilson(k, r["discovery_size"])
        w = r["weighted"]
        runs.append({"seed": seed, "true": r["true_rate"], "naive": r["naive_fraction"], "wilson": [lo, hi],
                     "naive_covered": lo <= r["true_rate"] <= hi, "weighted": w["estimate"], "weighted_ci": w["ci95"],
                     "weighted_covered": r["covered"]})
    return {
        "seeds": seeds, "production": production, "runs": runs,
        "naive_bias_pp": statistics.fmean(x["naive"] - x["true"] for x in runs) * 100,
        "weighted_bias_pp": statistics.fmean(x["weighted"] - x["true"] for x in runs) * 100,
        "naive_coverage": sum(x["naive_covered"] for x in runs),
        "weighted_coverage": sum(x["weighted_covered"] for x in runs),
        "mean_true_rate": statistics.fmean(x["true"] for x in runs),
    }


def _single_request_n19(n: int = 50) -> int:
    """Replay N19's requests once each with no faults; count decision differences."""
    reqs = [{"payment_id": r["payment_id"], "score_hint": 0.2} for r in state_scenarios.data.traffic(n)]
    base = state_scenarios.snap("resilience", {"risk_model": {"attempts": 1, "timeout_ms": 300, "backoff_ms": 100}}, 4)
    cand = state_scenarios.snap("resilience", {"risk_model": {"attempts": 3, "timeout_ms": 300, "backoff_ms": 100}}, 5)
    handler = state_scenarios.fraud_check.handler
    return sum(run_with_faults(handler, r, base, None)["body"] != run_with_faults(handler, r, cand, None)["body"]
               for r in reqs)


def c3_sequences() -> dict[str, Any]:
    n18 = state_scenarios.n18()
    n19 = state_scenarios.n19()
    n19_single = _single_request_n19()
    return {
        "N18": {"single_request_differences": n18["single_request_differences"],
                "single_request": "caught" if n18["single_request_differences"] else "missed",
                "sequences": "caught" if n18["verdict"] == "BLOCKED" else "missed",
                "sequences_verdict": n18["verdict"], "of": n18["sequences"]},
        "N19": {"single_request_differences": n19_single,
                "single_request": "caught" if n19_single else "missed",
                "faults": "caught" if n19["verdict"] == "BLOCKED" else "missed",
                "faults_verdict": n19["verdict"],
                "checks": sorted({f"{r['plan']}: {r['check']}" for r in n19["reasons"]})},
    }


def run_components(quick: bool = False) -> dict[str, Any]:
    return {
        "C1": c1_repair(n=300 if quick else 2000),
        "C2": c2_sampling(seeds=2 if quick else 10, production=4000 if quick else 20000),
        "C3": c3_sequences(),
    }
