"""Minimum-weight hitting sets of conflicts (Reiter 1987; implicit hitting sets).

Exact when the union of conflicts is small (≤ 30 units by default): candidate
sets are enumerated in order of total weight. Above that, a greedy cover is
used and the result is labelled greedy with its approximation bound.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Hashable, Iterable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class HittingSet:
    units: frozenset[Hashable]
    weight: float
    exact: bool
    bound: str | None = None


def _hits(cand: frozenset, conflicts: list[frozenset]) -> bool:
    return all(cand & c for c in conflicts)


def minimum_hitting_set(
    conflicts: Iterable[Iterable[Hashable]],
    weights: Mapping[Hashable, float],
    exclude: Iterable[frozenset] = (),
    exact_limit: int = 30,
    max_size: int = 6,
) -> HittingSet | None:
    """Cheapest set hitting every conflict, skipping supersets of ``exclude``."""
    confs = [frozenset(c) for c in conflicts]
    excl = [frozenset(e) for e in exclude]
    universe = sorted({u for c in confs for u in c}, key=lambda u: (weights.get(u, 1.0), str(u)))
    if not confs:
        return HittingSet(frozenset(), 0.0, True) if not any(not e for e in excl) else None

    def w(s: frozenset) -> float:
        return sum(weights.get(u, 1.0) for u in s)

    if len(universe) <= exact_limit:
        # best-first search over subsets in order of weight
        heap: list[tuple[float, int, tuple]] = [(0.0, 0, ())]
        seen: set[frozenset] = set()
        counter = 0
        while heap:
            wt, _, items = heapq.heappop(heap)
            cand = frozenset(items)
            if cand in seen:
                continue
            seen.add(cand)
            if cand and _hits(cand, confs) and not any(e <= cand for e in excl):
                return HittingSet(cand, wt, True)
            if len(items) >= max_size:
                continue
            start = universe.index(items[-1]) + 1 if items else 0
            for u in universe[start:]:
                counter += 1
                heapq.heappush(heap, (wt + weights.get(u, 1.0), counter, items + (u,)))
        return None

    # greedy: repeatedly take the unit hitting the most remaining conflicts per weight
    remaining, chosen = list(confs), set()
    while remaining:
        best = max(universe, key=lambda u: sum(u in c for c in remaining) / weights.get(u, 1.0))
        chosen.add(best)
        remaining = [c for c in remaining if best not in c]
    cand = frozenset(chosen)
    if any(e <= cand for e in excl):
        return None
    h = sum(1 / k for k in range(1, len(confs) + 1))
    return HittingSet(cand, w(cand), False, bound=f"greedy, within H({len(confs)}) = {h:.2f} x optimum"
                      if not math.isinf(h) else "greedy")
