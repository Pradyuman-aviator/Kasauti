"""Two samples with different jobs (§7.5).

- Capture keeps a stratified sample of production traffic and counts what it
  saw per stratum, so every capsule has a known capture probability.
- The discovery set (targeted: regression, path-targeted, decision strata) finds
  failures. It is biased by design and never feeds a rate.
- The estimation set is a stratified random sample of the captured requests,
  at least 20% of the budget and at least 400 requests. Each request's
  inclusion probability = capture probability x selection probability.
"""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

Req = dict[str, Any]


@dataclass
class Captured:
    request: Req
    stratum: str
    capture_prob: float


def capture(traffic: list[Req], stratum: Callable[[Req], str], keep: Callable[[str], float],
            seed: int = 1) -> tuple[list[Captured], dict[str, dict[str, int]]]:
    """Bernoulli capture per stratum with recorded counts (seen, kept)."""
    rng = random.Random(seed)
    counts: dict[str, dict[str, int]] = defaultdict(lambda: {"seen": 0, "kept": 0})
    out = []
    for r in traffic:
        s = stratum(r)
        p = keep(s)
        counts[s]["seen"] += 1
        if rng.random() < p:
            counts[s]["kept"] += 1
            out.append(Captured(r, s, p))
    return out, dict(counts)


def estimation_sample(captured: list[Captured], size: int, seed: int = 2) -> list[tuple[Req, float, str]]:
    """Stratified random sample, proportional to each stratum's estimated traffic share.

    Returns (request, inclusion_probability, stratum).
    """
    rng = random.Random(seed)
    by: dict[str, list[Captured]] = defaultdict(list)
    for c in captured:
        by[c.stratum].append(c)
    est_traffic = {s: sum(1 / c.capture_prob for c in cs) for s, cs in by.items()}
    total = sum(est_traffic.values())
    out = []
    for s, cs in sorted(by.items()):
        n_s = max(1, min(len(cs), round(size * est_traffic[s] / total)))
        chosen = rng.sample(cs, n_s)
        sel = n_s / len(cs)
        out.extend((c.request, c.capture_prob * sel, s) for c in chosen)
    return out


def discovery_set(captured: list[Captured], is_targeted: Callable[[Req], bool], budget: int,
                  seed: int = 3) -> list[Req]:
    """Targeted requests first (those reading changed paths), then fill by stratum."""
    rng = random.Random(seed)
    targeted = [c.request for c in captured if is_targeted(c.request)]
    rng.shuffle(targeted)
    picked = targeted[:budget]
    if len(picked) < budget:
        rest = [c.request for c in captured if not is_targeted(c.request)]
        rng.shuffle(rest)
        picked += rest[: budget - len(picked)]
    return picked
