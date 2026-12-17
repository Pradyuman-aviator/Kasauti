"""S10 gate fuzz (SIMULATED traffic, §14.1): 200 bad and 200 benign mutations of the LPG.

The last-known-good `risk-features` v42 is mutated across seven bad classes
and five benign classes (the generators in `bench.harness`). Each mutation
goes through the pre-deploy gates on a 200-request corpus. Ground truth is
the bench oracle: a separate 3,000-request replay (seed 777) that checks
crashes and the contract's invariants. A mutation meant to be bad that the
oracle finds harmless is reported, not counted as a miss.
"""

from __future__ import annotations

from typing import Any

from bench.harness import run

GATES = ("B1 JSON Schema", "B3 historical invariants", "B4 replay, crashes only", "B6 Kasauti")


def run_s10(n_bad: int = 200, n_benign: int = 200, seed: int = 0, corpus_n: int = 200,
            oracle_n: int = 3000) -> dict[str, Any]:
    r = run(n_bad=n_bad, n_benign=n_benign, seed=seed, corpus_n=corpus_n, oracle_n=oracle_n)
    b6 = r["gates"]["B6 Kasauti"]
    benign_blocked = sum(n for k, n in b6["false_block_kinds"].items() if k.endswith("(intended benign)"))
    print(f"\n== S10 gate fuzz: {n_bad} bad + {n_benign} benign mutations of risk-features v42 "
          f"(SIMULATED traffic, {corpus_n}-request corpus; oracle replays {oracle_n} other requests)")
    print(f"  oracle: {r['harmful']} harmful, {r['harmless']} harmless; "
          f"{r['mislabelled_intent']} meant-bad mutations are harmless ({', '.join(r['intended_bad_but_harmless'])})")
    for name in GATES:
        g = r["gates"][name]
        lo, hi = g["recall_ci95"]
        print(f"  {name:<28} caught {g['caught']:>3} of {r['harmful']} harmful "
              f"(95% CI {lo:.0%}-{hi:.0%}); blocked {g['false_blocks']:>3} of {r['harmless']} harmless")
    print(f"  B6 per harmful class: {b6['per_kind']}")
    print(f"  B6 blocked {benign_blocked} of {n_benign} benign mutations; harmless blocks by kind: "
          f"{b6['false_block_kinds'] or 'none'}")
    return {"summary": {k: v for k, v in r.items() if k != "per_seed"}, "b6_benign_blocked": benign_blocked,
            "label": "SIMULATED traffic; MEASURED outcomes"}
