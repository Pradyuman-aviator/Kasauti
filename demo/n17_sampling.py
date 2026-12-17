"""N17: biased sampling gives a wrong blast radius; the weighted estimate doesn't (SIMULATED).

The change is v43's velocity edit alone: it changes decisions only for
high-velocity new devices, a rare class. Capture keeps new-device requests
far more often, and the targeted discovery set is all new devices, so the
naive fraction "changed / replayed" overstates the production rate.
"""

from __future__ import annotations

import dataclasses
import statistics
from typing import Any

from demo.chillar_pay import data
from demo.scenarios_local import n1_input
from kasauti.blast.estimate import naive_fraction, weighted_rate
from kasauti.corpus.sample import capture, discovery_set, estimation_sample
from kasauti.diff.units import apply_units, diff
from kasauti.verify.engine import verify


def stratum(r: dict[str, Any]) -> str:
    return f"{'new' if r['device']['is_new'] else 'known'}:{r['channel']}"


def keep(s: str) -> float:
    return 0.5 if s.startswith("new") else 0.05


def velocity_only(inp):
    units = [u for u in diff(inp.baseline, inp.candidate) if u.id == "device_rules.new_device.velocity_limit_per_hour"]
    return dataclasses.replace(inp, candidate=apply_units(inp.baseline, units), change_request=None)


def changed_set(inp, corpus) -> set[str]:
    return set(verify(dataclasses.replace(inp, corpus=corpus, noise_runs=False)).changed_ids)


def run(seed: int = 0, production: int = 20000) -> dict[str, Any]:
    base = velocity_only(n1_input(n=10))
    traffic = data.traffic(production, seed=1000 + seed)
    true_rate = len(changed_set(base, traffic)) / len(traffic)

    captured, counts = capture(traffic, stratum, keep, seed=seed)
    disc = discovery_set(captured, lambda r: r["device"]["is_new"], budget=1600, seed=seed)
    disc_changed = changed_set(base, disc)
    naive = naive_fraction(len(disc_changed), len(disc))

    est = estimation_sample(captured, size=400, seed=seed)
    est_changed = changed_set(base, [r for r, _, _ in est])
    rows = [(r["payment_id"] in est_changed, p, s) for r, p, s in est]
    w = weighted_rate(rows, seed=seed, population_size=sum(c["seen"] for c in counts.values()))
    return {"true_rate": true_rate, "naive_fraction": naive, "weighted": w.to_json(),
            "covered": w.low <= true_rate <= w.high, "discovery_size": len(disc), "estimation_size": len(est),
            "capture_counts": counts}


def run_n17(seeds: int = 10) -> dict[str, Any]:
    if seeds < 1:
        raise ValueError("N17 requires at least one seed")
    runs = [run(s) for s in range(seeds)]
    first = runs[0]
    covered = sum(r["covered"] for r in runs)
    naive_bias = statistics.fmean(r["naive_fraction"] - r["true_rate"] for r in runs)
    weighted_bias = statistics.fmean(r["weighted"]["estimate"] - r["true_rate"] for r in runs)
    print("\n== N17 biased sampling vs weighted estimate (SIMULATED traffic, 20,000 requests per seed)")
    print(f"  true production rate (all requests replayed):   {first['true_rate']:.2%}")
    print(f"  naive fraction from the targeted corpus:         {first['naive_fraction']:.2%}  "
          f"({first['naive_fraction'] / max(first['true_rate'], 1e-9):.1f}x the true rate)")
    w = first["weighted"]
    print(f"  weighted estimate, estimation set (n={w['n']}):      {w['estimate']:.2%}  "
          f"95% CI {w['ci95'][0]:.2%} to {w['ci95'][1]:.2%}  [ESTIMATED]")
    print(f"  interval contained the true rate in {covered} of {seeds} seeds (target about 95%)  [MEASURED]")
    print(f"  mean signed bias across seeds: naive {naive_bias * 100:+.3f} pp, "
          f"weighted {weighted_bias * 100:+.3f} pp  [MEASURED against SIMULATED truth]")
    return {"runs": runs, "covered": covered, "seeds": seeds,
            "naive_bias": naive_bias, "weighted_bias": weighted_bias, "interval_coverage": covered / seeds}
