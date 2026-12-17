"""Conservative structural expectations learned from deployed snapshots."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


def _kind(value: Any) -> str:
    return "number" if type(value) in (int, float) else type(value).__name__


@dataclass(frozen=True)
class StructuralExpectation:
    path: tuple[str, ...]
    kind: str
    observations: int

    def finding(self, candidate: dict[str, Any]) -> dict[str, Any] | None:
        value: Any = candidate
        for key in self.path:
            if not isinstance(value, dict) or key not in value:
                observed = "missing"
                break
            value = value[key]
        else:
            observed = _kind(value)
        if observed == self.kind:
            return None
        return {
            "kind": "static",
            "tier": "T1",
            "id": "deployed-structure-drift",
            "field": ".".join(self.path),
            "expected": self.kind,
            "observed": observed,
            "observations": self.observations,
            "label": "MEASURED",
            "effect": "REVIEW_REQUIRED",
        }


def mine_structure(
    snapshots: list[dict[str, Any]],
    *,
    variable_key_paths: frozenset[tuple[str, ...]] = frozenset(),
) -> list[StructuralExpectation]:
    """Mine stable paths and types shared by at least two deployed revisions."""
    if len(snapshots) < 2:
        return []
    rules = []

    def visit(paths: tuple[str, ...], values: list[dict[str, Any]]) -> None:
        common = set(values[0]).intersection(*values[1:])
        for key in sorted(common):
            path = (*paths, key)
            children = [value[key] for value in values]
            kinds = {_kind(child) for child in children}
            if len(kinds) != 1:
                continue
            kind = kinds.pop()
            rules.append(StructuralExpectation(path, kind, len(snapshots)))
            if kind == "dict" and path not in variable_key_paths:
                visit(path, children)

    visit((), snapshots)
    return rules
