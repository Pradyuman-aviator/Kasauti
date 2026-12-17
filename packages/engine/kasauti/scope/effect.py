"""Scope analysis: intent versus effect (§7.8).

Replays a destructive job against a read-only inventory snapshot. Destructive
calls are stubbed and counted, never executed. The effect counts unique
resource IDs, expands declared cascades, and is compared with an independent
scope authorization and the contract's hard limits.

The result includes the attested target set: the exact IDs the job would act
on, which the scope guard enforces when the job really runs (#23).
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from kasauti.configaccess import config_override


class Unmeasurable(Exception):
    """The job did something the inventory or cascade rules can't account for."""


@dataclass
class Inventory:
    resources: list[dict[str, Any]]            # {"id", "type", "status", "parent"?}

    def by_type(self, rtype: str) -> list[dict[str, Any]]:
        return [r for r in self.resources if r["type"] == rtype]

    def digest(self) -> str:
        blob = json.dumps(sorted(self.resources, key=lambda r: r["id"]), sort_keys=True).encode()
        return hashlib.sha256(blob).hexdigest()


@dataclass
class CountingClient:
    """Serves reads from the inventory; records destructive calls instead of making them."""
    inventory: Inventory
    cascades: list[dict[str, str]]              # [{"from": "merchant", "to": "mandate"}]
    targets: set[str] = field(default_factory=set)
    calls: int = 0

    def list_mandates(self, status: str) -> list[dict[str, Any]]:
        return [dict(m) for m in self.inventory.by_type("mandate") if m["status"] == status]

    def cancel_mandate(self, mandate_id: str) -> None:
        self._destroy("mandate", mandate_id)

    def delete_merchant(self, merchant_id: str) -> None:
        self._destroy("merchant", merchant_id)

    def cancel_mandates(self, mandate_ids: list[str]) -> None:
        """Bulk API: every ID counts once, duplicates included only once."""
        for mid in mandate_ids:
            self._destroy("mandate", mid)

    def delete_where(self, rtype: str, selector: dict[str, str]) -> int:
        """Selector API (e.g. {"status": "SELECTED"} or {"id": "mdt_7*"}): expanded against the
        inventory with shell-style wildcards, then counted like single deletes."""
        if not isinstance(selector, dict) or not selector:
            raise Unmeasurable(f"empty or unsupported selector on {rtype}: {selector!r}")
        matches = [r for r in self.inventory.by_type(rtype)
                   if all(isinstance(v, str) and fnmatch.fnmatchcase(str(r.get(k, "")), v) for k, v in selector.items())]
        for r in matches:
            self._destroy(rtype, r["id"])
        return len(matches)

    def _destroy(self, rtype: str, rid: str) -> None:
        self.calls += 1
        if not any(r["id"] == rid and r["type"] == rtype for r in self.inventory.resources):
            raise Unmeasurable(f"destructive call on {rtype} {rid}, which is not in the inventory snapshot")
        self.targets.add(rid)
        for rule in self.cascades:
            if rule["from"] == rtype:
                for child in self.inventory.by_type(rule["to"]):
                    if child.get("parent") == rid:
                        self._destroy(rule["to"], child["id"])


@dataclass
class ScopeResult:
    verdict: str
    effect: int
    inventory_size: int
    authorized_abs: int | None
    message: str
    target_set: list[str]
    target_set_sha256: str
    inventory_digest: str

    def to_json(self) -> dict[str, Any]:
        return self.__dict__.copy()


def measure(job: Callable[[Any], Any], plan: dict[str, Any], inventory: Inventory,
            cascades: list[dict[str, str]], authorization: dict[str, Any] | None,
            hard_limits: dict[str, float], author: str | None = None) -> ScopeResult:
    client = CountingClient(inventory, cascades)
    total = len(inventory.resources)
    try:
        with config_override({"cleanup-plan": {"version": "candidate", "data": plan}}):
            job(client)
    except Unmeasurable as exc:
        return ScopeResult("INCONCLUSIVE", -1, total, None, f"Cannot measure effect: {exc}", [], "", inventory.digest())

    targets = sorted(client.targets)
    effect = len(targets)
    pct = 100.0 * effect / max(total, 1)
    digest = hashlib.sha256("\n".join(targets).encode()).hexdigest()
    hard_abs, hard_pct = hard_limits.get("abs", float("inf")), hard_limits.get("pct", 100.0)

    if authorization and author and authorization.get("authorized_by") == author:
        authorization = None                       # an author can't authorize its own scope
    auth_abs = authorization.get("max_targets_abs") if authorization else None
    auth_pct = authorization.get("max_targets_pct", 100.0) if authorization else None

    if effect > hard_abs or pct > hard_pct:
        verdict = "BLOCKED"
    elif authorization is None:
        verdict = "REVIEW_REQUIRED" if effect > 0 else "PASS"
    elif effect > auth_abs or pct > auth_pct:
        verdict = "BLOCKED"
    else:
        verdict = "PASS"
    auth_txt = f"Authorized <= {auth_abs}" if auth_abs is not None else "No independent authorization"
    msg = f"{auth_txt}. Effect {effect:,} of {total:,}. {verdict}."
    return ScopeResult(verdict, effect, total, auth_abs, msg, targets, digest, inventory.digest())
