"""Blast radius with honest uncertainty (§7.9).

- `found`: a count over all replays. MEASURED, labelled "targeted, not a rate".
- `rate`: from the estimation set only. A weighted (Hajek / Horvitz-Thompson)
  estimate using inclusion probabilities, with a 95% interval from a stratified
  bootstrap (fixed seed). With no observed change, the one-sided bound 3/n
  (rule of three) is reported, not zero.
"""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass


@dataclass
class RateEstimate:
    estimate: float
    low: float
    high: float
    n: int
    method: str
    label: str = "ESTIMATED"

    def to_json(self) -> dict:
        return {"estimate": round(self.estimate, 5), "ci95": [round(self.low, 5), round(self.high, 5)],
                "n": self.n, "method": self.method, "label": self.label}


def _hajek(rows: list[tuple[bool, float]]) -> float:
    num = sum(1 / p for changed, p in rows if changed)
    den = sum(1 / p for _, p in rows)
    return num / den if den else 0.0


def weighted_rate(rows: list[tuple[bool, float, str]], resamples: int = 2000, seed: int = 7) -> RateEstimate:
    """rows: (changed, inclusion_probability, stratum)."""
    n = len(rows)
    if n == 0:
        return RateEstimate(0.0, 0.0, 1.0, 0, "no estimation sample")
    if not any(c for c, _, _ in rows):
        return RateEstimate(0.0, 0.0, min(1.0, 3 / n), n, "rule of three (no change observed)")
    est = _hajek([(c, p) for c, p, _ in rows])
    by: dict[str, list[tuple[bool, float]]] = defaultdict(list)
    for c, p, s in rows:
        by[s].append((c, p))
    rng = random.Random(seed)
    boots = []
    for _ in range(resamples):
        sample: list[tuple[bool, float]] = []
        for rs in by.values():
            sample.extend(rng.choice(rs) for _ in rs)
        boots.append(_hajek(sample))
    boots.sort()
    return RateEstimate(est, boots[int(0.025 * resamples)], boots[int(0.975 * resamples) - 1], n,
                        f"Hajek-weighted estimate, stratified bootstrap ({resamples} resamples, seed {seed})")


def naive_fraction(changed: int, n: int) -> float:
    return changed / n if n else 0.0
