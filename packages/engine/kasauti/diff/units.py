"""Structural diff of two JSON configs, grouped into change units (§6.2, §7.11).

A change unit is the smallest group of edits that keeps the config
well-formed. Here that means:
  - a changed leaf value is one unit;
  - an added or removed subtree (a new category, a deleted rule) is one unit,
    so a new category always arrives together with its required keys.

Paths are tuples of keys. Lists are treated as leaf values (configs in this
project key collections by name, which keeps paths stable). An empty path
replaces the root value.
"""

from __future__ import annotations

import copy
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

_MISSING = object()


@dataclass(frozen=True)
class Unit:
    path: tuple[str, ...]
    old: Any
    new: Any

    @property
    def id(self) -> str:
        # Escape "." (and "\\") inside keys so ("a.b",) and ("a", "b") get different ids;
        # repair keys units by id, and a collision silently dropped one of the two edits.
        return ".".join(p.replace("\\", "\\\\").replace(".", "\\.") for p in self.path)

    @property
    def kind(self) -> str:
        if self.old is _MISSING:
            return "add"
        if self.new is _MISSING:
            return "remove"
        return "change"

    def to_json(self) -> dict[str, Any]:
        return {
            "path": self.id,
            "kind": self.kind,
            "old": None if self.old is _MISSING else self.old,
            "new": None if self.new is _MISSING else self.new,
        }


def _json_equal(old: Any, new: Any) -> bool:
    if isinstance(old, bool) != isinstance(new, bool):
        return False
    if isinstance(old, dict) and isinstance(new, dict):
        return old.keys() == new.keys() and all(_json_equal(value, new[key]) for key, value in old.items())
    if isinstance(old, list) and isinstance(new, list):
        return len(old) == len(new) and all(_json_equal(a, b) for a, b in zip(old, new, strict=True))
    return old == new


def diff(old: Any, new: Any, path: tuple[str, ...] = ()) -> list[Unit]:
    if isinstance(old, dict) and isinstance(new, dict):
        units: list[Unit] = []
        for key in sorted(set(old) | set(new), key=str):
            a = old.get(key, _MISSING)
            b = new.get(key, _MISSING)
            if a is _MISSING or b is _MISSING:
                units.append(Unit(path + (str(key),), a, b))
            else:
                units.extend(diff(a, b, path + (str(key),)))
        return units
    if not _json_equal(old, new):
        return [Unit(path, old, new)]
    return []


def apply_units(base: Any, units: Iterable[Unit]) -> Any:
    """Return ``base`` with the given units applied (baseline + subset)."""
    out = copy.deepcopy(base)
    for u in units:
        if not u.path:
            out = copy.deepcopy(u.new)
            continue
        parent = out
        for key in u.path[:-1]:
            parent = parent.setdefault(key, {})
        if u.new is _MISSING:
            parent.pop(u.path[-1], None)
        else:
            parent[u.path[-1]] = copy.deepcopy(u.new)
    return out
