"""Check cross-configuration contracts and plan safe, ordered changes."""

from __future__ import annotations

from ast import Expression
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from kasauti.compare.expr import compile_expr, evaluate


@dataclass(frozen=True)
class ProfileVersion:
    version: str
    data: dict[str, Any]


@dataclass(frozen=True)
class Dependency:
    id: str
    consumer: str
    provider: str
    rule: str
    _expression: Expression = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_expression", compile_expr(self.rule))


@dataclass(frozen=True)
class Incompatibility:
    dependency: str
    consumer: str
    consumer_version: str | None
    provider: str
    provider_version: str | None
    reason: str


@dataclass(frozen=True)
class Plan:
    verdict: str
    order: tuple[str, ...] = ()
    incompatibilities: tuple[Incompatibility, ...] = ()


def check_snapshot(
    versions: Mapping[str, ProfileVersion], dependencies: Iterable[Dependency],
) -> tuple[Incompatibility, ...]:
    facts = []
    for dependency in dependencies:
        consumer = versions.get(dependency.consumer)
        provider = versions.get(dependency.provider)
        if consumer is None or provider is None:
            reason = "missing profile snapshot"
        else:
            try:
                if evaluate(dependency._expression, {"consumer": consumer.data, "provider": provider.data}):
                    continue
            except (ValueError, TypeError, LookupError, ArithmeticError):
                reason = "contract could not be evaluated"
            else:
                reason = "contract violated"
        facts.append(Incompatibility(
            dependency.id,
            dependency.consumer,
            consumer.version if consumer else None,
            dependency.provider,
            provider.version if provider else None,
            reason,
        ))
    return tuple(facts)


def plan_change_set(
    baseline: Mapping[str, ProfileVersion],
    changes: Mapping[str, ProfileVersion],
    dependencies: Iterable[Dependency],
    *,
    search_limit: int = 4096,
) -> Plan:
    """Find a deterministic rollout with a compatible snapshot after every step."""
    if search_limit < 1:
        raise ValueError("search_limit must be positive")
    edges = tuple(dependencies)
    final = check_snapshot({**baseline, **changes}, edges)
    if final:
        return Plan("BLOCKED", incompatibilities=final)
    names = sorted(changes, reverse=True)
    frontier: list[tuple[str, ...]] = [()]
    seen = {frozenset()}
    rejected: dict[Incompatibility, None] = {}
    while frontier:
        order = frontier.pop()
        if len(order) == len(names):
            return Plan("PASS", order)
        for name in names:
            if name in order:
                continue
            next_order = (*order, name)
            applied = frozenset(next_order)
            if applied in seen:
                continue
            if len(seen) >= search_limit:
                return Plan("INCONCLUSIVE", incompatibilities=tuple(rejected))
            seen.add(applied)
            projected = dict(baseline) | {key: changes[key] for key in next_order}
            facts = check_snapshot(projected, edges)
            if facts:
                rejected.update(dict.fromkeys(facts))
            else:
                frontier.append(next_order)
    return Plan("BLOCKED", incompatibilities=tuple(rejected))
