"""Contracts (§7.4, §10.4): comparators per field, invariants, permitted changes.

A contract is owned by people and versioned. It says which response fields
matter, how they may change, which invariants must always hold, and which
behaviour changes are pre-authorized (standing authorizations, §7.7).
"""

from __future__ import annotations

import fnmatch
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .expr import compile_expr, evaluate

MISSING = object()


def get_path(obj: Any, jpath: str) -> Any:
    """Resolve a simple JSONPath like ``$.decision`` or ``$.a.b``."""
    cur = obj
    for part in jpath.lstrip("$").lstrip(".").split("."):
        if not part:
            continue
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return MISSING
    return cur


@dataclass
class FieldRule:
    path: str
    comparator: str = "exact"
    critical: bool = False
    order: list[str] = field(default_factory=list)   # monotonic: least to most strict
    abs_tol: float = 0.0
    rel_tol: float = 0.0
    pattern: str | None = None
    max_ratio: float = 1.0                           # budget: allowed growth over the baseline

    def compare(self, old: Any, new: Any) -> str:
        """Return 'same', 'stricter' (allowed by monotonic) or 'changed'."""
        c = self.comparator
        if c == "ignore":
            return "same"
        if old is MISSING or new is MISSING:
            return "same" if old is new else "changed"
        if c == "numeric":
            if type(old) in (int, float) and type(new) in (int, float):
                tol = max(self.abs_tol, self.rel_tol * abs(old))
                return "same" if math.isclose(old, new, rel_tol=0, abs_tol=tol) else "changed"
            return "same" if type(old) is type(new) and old == new else "changed"
        if c == "set":
            if isinstance(old, list) and isinstance(new, list):
                return "same" if all(value in new for value in old) and all(value in old for value in new) else "changed"
            return "same" if old == new else "changed"
        if c == "pattern":
            ok = isinstance(new, str) and re.fullmatch(self.pattern or ".*", new) is not None
            return "same" if ok else "changed"
        if c == "budget":
            # A cost the handler reports (work counter, outbound calls...): falling is fine,
            # growing beyond max_ratio x baseline (+ abs_tol) is a change.
            if type(old) in (int, float) and type(new) in (int, float):
                # new <= old first: equal or falling values are never growth (old * ratio can round
                # below old, and for a negative old a ratio above 1 puts the bound below old)
                return "same" if new <= old or new <= old * self.max_ratio + self.abs_tol else "changed"
            return "same" if type(old) is type(new) and old == new else "changed"
        if c == "count":
            if type(old) is type(new) and isinstance(old, (list, dict, str)):
                return "same" if len(old) == len(new) else "changed"
            return "same" if type(old) is type(new) and old == new else "changed"
        if c == "monotonic":
            if old == new:
                return "same"
            if old in self.order and new in self.order and self.order.index(new) > self.order.index(old):
                return "stricter"
            return "changed"
        return "same" if old == new else "changed"


@dataclass
class Invariant:
    id: str
    rule: str
    category: str = "other"
    overridable: bool = True
    blocks_on_generated: bool = False

    def __post_init__(self) -> None:
        self._compiled = compile_expr(self.rule)

    def holds(self, ctx: dict[str, Any]) -> bool:
        return bool(evaluate(self._compiled, ctx))

    def check(self, ctx: dict[str, Any]) -> bool | None:
        """True / False, or None when the rule cannot be evaluated (missing names, bad types)."""
        try:
            return self.holds(ctx)
        except Exception:
            return None


@dataclass
class Permission:
    """A permitted behaviour change: a standing authorization or a declared intent."""
    id: str
    field: str
    transitions: list[tuple[str, str]]
    authorized: bool
    max_share: float = 1.0          # per request class
    source: str = "standing"        # "standing" | "intent"
    path: str | None = None         # config path the intent is about, if any
    authorization: str | None = None
    config_paths: list[str] | None = None  # glob patterns of config edits this permission is for

    def covers(self, fld: str, old: Any, new: Any) -> bool:
        return fld == self.field and (old, new) in self.transitions

    def outside_scope(self, changed: list[str]) -> list[str]:
        """Changed config paths this permission was not granted for (none when it is unscoped)."""
        if not self.config_paths:
            return []
        return [c for c in changed if not any(fnmatch.fnmatchcase(c, g) for g in self.config_paths)]


@dataclass
class Contract:
    profile: str
    consumer: str
    critical: bool
    fields: list[FieldRule]
    invariants: list[Invariant]
    derived: dict[str, str]
    permissions: list[Permission]
    raw: dict[str, Any]

    @classmethod
    def load(cls, path: str | Path) -> Contract:
        return cls.from_dict(yaml.safe_load(Path(path).read_text(encoding="utf-8")))

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Contract:
        fields = [FieldRule(path=p, **spec) for p, spec in (d.get("fields") or {}).items()]
        invs = [Invariant(**i) for i in d.get("invariants") or []]
        perms = [_perm(p, "standing") for p in d.get("permitted_changes") or []]
        return cls(d["profile"], d["consumer"], bool(d.get("critical")), fields, invs,
                   d.get("derived") or {}, perms, d)

    def with_intents(self, change_request: dict[str, Any] | None) -> Contract:
        if not change_request:
            return self
        extra = [_perm(p, "intent") for p in change_request.get("intents") or []]
        return Contract(self.profile, self.consumer, self.critical, self.fields, self.invariants,
                        self.derived, self.permissions + extra, self.raw)

    def context(self, request: dict[str, Any], body: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        ctx: dict[str, Any] = {**request, **(body or {}), "request": request, "response": body, "config": config}
        for name, expr in self.derived.items():
            try:
                ctx[name] = evaluate(expr, ctx)
            except Exception:  # a missing path makes the derived value unknown, never a crash
                ctx[name] = None
        return ctx


def _perm(p: dict[str, Any], source: str) -> Permission:
    return Permission(
        id=p["id"], field=p.get("field", "$.decision"),
        transitions=[tuple(t) for t in p["transitions"]],  # type: ignore[misc]
        authorized=bool(p.get("authorized", False)), max_share=float(p.get("max_share", 1.0)),
        source=source, path=p.get("path"), authorization=p.get("authorization"),
        config_paths=list(p["config_paths"]) if p.get("config_paths") else None,
    )
