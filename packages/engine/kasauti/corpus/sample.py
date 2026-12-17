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

import heapq
import math
import random
from collections import defaultdict
from collections.abc import Callable, Collection
from dataclasses import dataclass
from itertools import zip_longest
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
        if not math.isfinite(p) or not 0 <= p <= 1:
            raise ValueError("Capture probability must be between zero and one")
        counts[s]["seen"] += 1
        if rng.random() < p:
            counts[s]["kept"] += 1
            out.append(Captured(r, s, p))
    return out, dict(counts)


def estimation_sample(captured: list[Captured], size: int, seed: int = 2) -> list[tuple[Req, float, str]]:
    """Stratified random sample, proportional to each stratum's estimated traffic share.

    Returns (request, inclusion_probability, stratum).
    """
    if size < 0:
        raise ValueError("Sample size must be nonnegative")
    if not size or not captured:
        return []
    rng = random.Random(seed)
    by: dict[str, list[Captured]] = defaultdict(list)
    for c in captured:
        if not math.isfinite(c.capture_prob) or not 0 < c.capture_prob <= 1:
            raise ValueError("Captured requests need a positive capture probability")
        by[c.stratum].append(c)
    size = min(size, len(captured))
    if size < len(by):
        raise ValueError("Sample size must allow at least one request per captured stratum")
    est_traffic = {s: sum(1 / c.capture_prob for c in cs) for s, cs in by.items()}
    total = sum(est_traffic.values())
    quotas = dict.fromkeys(by, 1)
    targets = {s: size * volume / total for s, volume in est_traffic.items()}
    available = [(1 - targets[s], s) for s, cs in by.items() if len(cs) > 1]
    heapq.heapify(available)
    for _ in range(size - len(by)):
        _, stratum = heapq.heappop(available)
        quotas[stratum] += 1
        if quotas[stratum] < len(by[stratum]):
            heapq.heappush(available, (quotas[stratum] - targets[stratum], stratum))
    out = []
    for s, cs in sorted(by.items()):
        n_s = quotas[s]
        chosen = rng.sample(cs, n_s)
        sel = n_s / len(cs)
        out.extend((c.request, c.capture_prob * sel, s) for c in chosen)
    return out


def discovery_set(
    captured: list[Captured],
    is_targeted: Callable[[Req], bool],
    budget: int,
    seed: int = 3,
    *,
    is_regression: Callable[[Req], bool] | None = None,
    changed_paths: Callable[[Req], Collection[str]] | None = None,
) -> list[Req]:
    """Prioritize regressions and changed paths, then cover traffic strata."""
    if budget < 0:
        raise ValueError("Discovery budget must be nonnegative")
    if not budget:
        return []
    order = list(range(len(captured)))
    random.Random(seed).shuffle(order)
    regression = [i for i in order if is_regression is not None and is_regression(captured[i].request)]
    picked = dict.fromkeys(regression[:budget])
    if changed_paths is not None and len(picked) < budget:
        paths = {i: set(changed_paths(captured[i].request)) for i in order}
        covered = set().union(*(paths[i] for i in picked))
        pending = {i: paths[i] for i in order if i not in picked}
        while pending and len(picked) < budget:
            best = max(pending, key=lambda i: len(pending[i] - covered))
            new_paths = pending.pop(best) - covered
            if not new_paths:
                break
            picked[best] = None
            covered.update(new_paths)

    targeted = [i for i in order if i not in picked and is_targeted(captured[i].request)]
    picked.update(dict.fromkeys(targeted[: budget - len(picked)]))
    if len(picked) < budget:
        strata: dict[str, list[int]] = defaultdict(list)
        for i in order:
            if i not in picked:
                strata[captured[i].stratum].append(i)
        for rows in zip_longest(*strata.values()):
            for i in rows:
                if i is not None and len(picked) < budget:
                    picked[i] = None
            if len(picked) == budget:
                break
    return [captured[i].request for i in picked]
