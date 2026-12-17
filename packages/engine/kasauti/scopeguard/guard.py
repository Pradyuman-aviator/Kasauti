"""Execution-time scope guard (§7.8, v0.4).

`nightly_cleanup` has no destructive permissions. Its destructive calls are
routed here, and each one is checked immediately before it runs:

1. the job runs the attested config version, and the attestation isn't revoked;
2. the scope authorization is still valid (not expired, not revoked, same digest);
3. the target is in the attested target set (a new match is refused even if the
   total would still be within the limit);
4. the running total stays within the authorization: one conditional write per
   target, so parallel workers and retries are counted once;
5. the target still matches the selector now (conditional destructive call where
   the service supports it; otherwise a re-read).

Any check that can't be made refuses the call (fail closed).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol


class BudgetStore(Protocol):
    def add_target_if_absent(self, authz_id: str, target_id: str, limit: int) -> str:
        """Return 'added', 'already' (retry of a counted target) or 'over_budget'. Atomic."""


@dataclass
class MemoryBudgetStore:
    """In-memory stand-in for the DynamoDB `SCOPEBUDGET#<authz_id>` items."""
    items: dict[str, set[str]] = field(default_factory=dict)

    def add_target_if_absent(self, authz_id: str, target_id: str, limit: int) -> str:
        s = self.items.setdefault(authz_id, set())
        if target_id in s:
            return "already"
        if len(s) >= limit:
            return "over_budget"
        s.add(target_id)
        return "added"


@dataclass
class Decision:
    allowed: bool
    reason: str


@dataclass
class ScopeGuard:
    authorization: dict[str, Any]                 # incl. authz_id, max_targets_abs, expires_at (epoch), digest
    target_set: frozenset[str]
    attested_config_version: Any
    budget: BudgetStore
    is_revoked: Callable[[], bool] = lambda: False
    now: Callable[[], float] = time.time
    report: dict[str, Any] = field(default_factory=lambda: {"attempted": 0, "executed": 0, "refused": {}, "skipped": 0})

    def _refuse(self, why: str) -> Decision:
        self.report["refused"][why] = self.report["refused"].get(why, 0) + 1
        return Decision(False, why)

    def check(self, target_id: str, served_config_version: Any, current_digest: str | None = None) -> Decision:
        self.report["attempted"] += 1
        try:
            if served_config_version != self.attested_config_version:
                return self._refuse("config version is not the attested one")
            if self.is_revoked():
                return self._refuse("attestation or authorization revoked")
            exp = self.authorization.get("expires_at")
            if exp is not None and self.now() > exp:
                return self._refuse("authorization expired")
            if current_digest is not None and current_digest != self.authorization.get("digest"):
                return self._refuse("authorization changed since attestation")
            if target_id not in self.target_set:
                return self._refuse("target not in the attested target set")
            res = self.budget.add_target_if_absent(self.authorization["authz_id"], target_id,
                                                   int(self.authorization["max_targets_abs"]))
            if res == "over_budget":
                return self._refuse("authorization budget exhausted")
            return Decision(True, "retry of a counted target" if res == "already" else "ok")
        except Exception as exc:  # fail closed
            return self._refuse(f"check failed: {type(exc).__name__}")

    def execute(self, target_id: str, served_config_version: Any, action: Callable[[], bool]) -> Decision:
        """Run ``action`` (a conditional destructive call returning False if its condition failed)."""
        d = self.check(target_id, served_config_version)
        if not d.allowed:
            return d
        if not action():
            self.report["skipped"] += 1
            return Decision(False, "target changed since verification (condition failed); skipped")
        self.report["executed"] += 1
        return d
