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


@dataclass(frozen=True)
class OrderCheck:
    """One requested rollout order, checked snapshot by snapshot."""
    order: tuple[str, ...]
    verdict: str                                   # PASS | REFUSED
    failed_step: int | None = None                 # 1-based step whose snapshot is incompatible
    snapshot: tuple[tuple[str, str], ...] = ()     # (profile, version) live after that step
    incompatibilities: tuple[Incompatibility, ...] = ()


def check_order(
    baseline: Mapping[str, ProfileVersion],
    changes: Mapping[str, ProfileVersion],
    order: Iterable[str],
    dependencies: Iterable[Dependency],
) -> OrderCheck:
    """Verify every intermediate snapshot of one requested order (§7.10, N7).

    AppConfig deploys one profile at a time per environment, so each prefix of
    the order is a snapshot that is really live. The first incompatible one
    refuses the order.
    """
    steps = tuple(order)
    if sorted(steps) != sorted(changes):
        raise ValueError("the order must name every changed profile exactly once")
    edges = tuple(dependencies)
    live = dict(baseline)
    for i, name in enumerate(steps, 1):
        live[name] = changes[name]
        facts = check_snapshot(live, edges)
        if facts:
            snap = tuple(sorted((k, v.version) for k, v in live.items()))
            return OrderCheck(steps, "REFUSED", i, snap, facts)
    return OrderCheck(steps, "PASS")


def _fact_key(fact: Incompatibility) -> tuple[str, str, str | None, str, str | None]:
    return (fact.dependency, fact.consumer, fact.consumer_version, fact.provider, fact.provider_version)


@dataclass
class IncompatibilityMemory:
    """Known-incompatible combinations, remembered as facts with their evidence (§7.10).

    Only real contract violations are remembered. A missing snapshot or an
    expression that cannot be evaluated fails closed but says nothing about
    the combination itself.
    """
    facts: dict[tuple[str, str, str | None, str, str | None], tuple[Incompatibility, str]] = field(
        default_factory=dict)

    def remember(self, facts: Iterable[Incompatibility], evidence: str) -> None:
        for fact in facts:
            if fact.reason == "contract violated":
                self.facts.setdefault(_fact_key(fact), (fact, evidence))

    def recall(
        self, versions: Mapping[str, ProfileVersion], dependencies: Iterable[Dependency],
    ) -> tuple[tuple[Incompatibility, str], ...]:
        found = []
        for dep in dependencies:
            consumer, provider = versions.get(dep.consumer), versions.get(dep.provider)
            if consumer is None or provider is None:
                continue
            hit = self.facts.get((dep.id, dep.consumer, consumer.version, dep.provider, provider.version))
            if hit:
                found.append(hit)
        return tuple(found)


@dataclass(frozen=True)
class SnapshotVerdict:
    verdict: str                                   # PASS | BLOCKED
    incompatibilities: tuple[Incompatibility, ...] = ()
    known: bool = False                            # blocked at once from a remembered fact
    evidence: tuple[str, ...] = ()


def verify_snapshot(
    versions: Mapping[str, ProfileVersion],
    dependencies: Iterable[Dependency],
    memory: IncompatibilityMemory,
    evidence: str,
) -> SnapshotVerdict:
    """Cross-config check of the snapshot a deployment would create (N6).

    A combination already known to be incompatible is BLOCKED at once, with the
    earlier evidence linked. Otherwise the declared contracts are checked and
    any violation is remembered under ``evidence``.
    """
    edges = tuple(dependencies)
    known = memory.recall(versions, edges)
    if known:
        return SnapshotVerdict("BLOCKED", tuple(f for f, _ in known), True, tuple(e for _, e in known))
    facts = check_snapshot(versions, edges)
    if facts:
        memory.remember(facts, evidence)
        return SnapshotVerdict("BLOCKED", facts, False, (evidence,))
    return SnapshotVerdict("PASS")
