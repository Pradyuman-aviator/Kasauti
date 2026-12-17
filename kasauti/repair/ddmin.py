"""Delta debugging: find a 1-minimal failure-inducing subset (Zeller & Hildebrandt, TSE 2002).

``test(subset)`` returns True when baseline + subset reproduces a blocking
finding. Used to find *conflicts* for corrective repair (§7.11): every repair
must remove at least one unit of each conflict.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TypeVar

T = TypeVar("T")


class Budget(Exception):
    pass


def ddmin(units: Sequence[T], fails: Callable[[list[T]], bool], max_tests: int = 200) -> list[T]:
    """Return a 1-minimal subset of ``units`` that still fails.

    Assumes ``fails(list(units))`` is True. Raises ``Budget`` past ``max_tests``.
    """
    tests = 0

    def run(sub: list[T]) -> bool:
        nonlocal tests
        tests += 1
        if tests > max_tests:
            raise Budget(f"ddmin exceeded {max_tests} tests")
        return fails(sub)

    current = list(units)
    n = 2
    while len(current) >= 2:
        chunk = len(current) / n
        parts = [current[round(i * chunk): round((i + 1) * chunk)] for i in range(n)]
        parts = [p for p in parts if p]
        reduced = False
        for p in parts:                                  # try a part alone
            if run(p):
                current, n, reduced = p, 2, True
                break
        if not reduced:
            for i in range(len(parts)):                  # try a complement
                comp = [u for j, p in enumerate(parts) if j != i for u in p]
                if comp and run(comp):
                    current, n, reduced = comp, max(n - 1, 2), True
                    break
        if not reduced:
            if n >= len(current):
                break
            n = min(len(current), n * 2)
    return current
