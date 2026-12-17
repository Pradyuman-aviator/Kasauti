"""Blast radius with honest uncertainty (§7.9).

- `found`: a count over all replays. MEASURED, labelled "targeted, not a rate".
- `rate`: from the estimation set only. Horvitz–Thompson uses the known
  population size; Hájek uses the estimated population size. The approximate
  95% interval uses a stratified bootstrap with a fixed seed.
- A stratum with no observed change reports a separate rule-of-three bound
  using the effective sample size under its weights.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import dataclass, field


@dataclass
class RateEstimate:
    estimate: float
    low: float
    high: float
    n: int
    method: str
    label: str = "ESTIMATED"
    zero_stratum_upper: dict[str, float] = field(default_factory=dict)

    def to_json(self) -> dict:
        return {"estimate": round(self.estimate, 5), "ci95": [round(self.low, 5), round(self.high, 5)],
                "n": self.n, "method": self.method, "label": self.label,
                "zero_stratum_upper": {s: round(bound, 5) for s, bound in self.zero_stratum_upper.items()}}


def _rate(rows: list[tuple[bool, float]], population_size: int | None) -> float:
    num = sum(1 / p for changed, p in rows if changed)
    den = population_size if population_size is not None else sum(1 / p for _, p in rows)
    return num / den


def _zero_upper(rows: list[tuple[bool, float]]) -> float:
    weights = [1 / p for _, p in rows]
    largest = max(weights)
    scaled = [w / largest for w in weights]
    effective_n = sum(scaled) ** 2 / sum(w * w for w in scaled)
    return min(1.0, 3 / effective_n)


def weighted_rate(
    rows: list[tuple[bool, float, str]], resamples: int = 2000, seed: int = 7,
    *, population_size: int | None = None,
) -> RateEstimate:
    """Estimate a rate from (changed, inclusion probability, stratum) observations."""
    n = len(rows)
    if resamples < 1 or (population_size is not None and population_size < n):
        raise ValueError("Require at least one resample and a population no smaller than the sample")
    if n == 0:
        return RateEstimate(0.0, 0.0, 1.0, 0, "no estimation sample")
    if any(not math.isfinite(p) or not 0 < p <= 1 or not math.isfinite(1 / p) for _, p, _ in rows):
        raise ValueError("Each inclusion probability must be positive, finite, and at most one")
    observations = [(c, p) for c, p, _ in rows]
    by: dict[str, list[tuple[bool, float]]] = defaultdict(list)
    for c, p, s in rows:
        by[s].append((c, p))
    zero_bounds = {s: _zero_upper(rs) for s, rs in sorted(by.items()) if not any(c for c, _ in rs)}
    if len(zero_bounds) == len(by):
        return RateEstimate(0.0, 0.0, _zero_upper(observations), n, "rule of three (effective sample size)",
                            zero_stratum_upper=zero_bounds)
    est = _rate(observations, population_size)
    rng = random.Random(seed)
    boots = []
    for _ in range(resamples):
        sample: list[tuple[bool, float]] = []
        for _, rs in sorted(by.items()):
            sample.extend(rng.choice(rs) for _ in rs)
        boots.append(_rate(sample, population_size))
    boots.sort()
    method = "Horvitz–Thompson" if population_size is not None else "Hájek"
    low, high = boots[int(0.025 * (resamples - 1))], boots[math.ceil(0.975 * (resamples - 1))]
    return RateEstimate(est, low, high, n, f"{method} estimate, stratified bootstrap ({resamples} resamples, seed {seed})",
                        zero_stratum_upper=zero_bounds)


def naive_fraction(changed: int, n: int) -> float:
    return changed / n if n else 0.0
