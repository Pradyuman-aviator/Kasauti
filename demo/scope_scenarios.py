"""Scope scenarios (SIMULATED): S6 empty selector, N8 cascade."""

from __future__ import annotations

import random
from typing import Any

from demo.chillar_pay import nightly_cleanup
from kasauti.scope.effect import Inventory, measure

CASCADES = [{"from": "merchant", "to": "mandate"}]
HARD_LIMITS = {"abs": 50, "pct": 1.0}
AUTHZ = {"authz_id": "AZ-31", "max_targets_abs": 5, "max_targets_pct": 0.5,
         "author_of_change": "role/cleanup-agent", "authorized_by": "role/ops-lead"}


def inventory(seed: int = 20) -> Inventory:
    """4,306 resources: 300 merchants and 4,006 mandates, 1,100 of them in SELECTED."""
    rng = random.Random(seed)
    merchants = [{"id": f"m{i:04d}", "type": "merchant", "status": "ACTIVE"} for i in range(300)]
    mandates = []
    for i in range(4006):
        mandates.append({"id": f"md{i:05d}", "type": "mandate", "status": "SELECTED" if i < 1100 else "ACTIVE",
                         "parent": merchants[rng.randrange(300)]["id"]})
    return Inventory(merchants + mandates)


def plan(pending: list[str] | None = None, merchants: list[str] | None = None) -> dict[str, Any]:
    return {"selected_status": "SELECTED", "pending_delete": pending or [], "delete_merchants": merchants or []}


def s6() -> Any:
    return measure(nightly_cleanup.run, plan([]), inventory(), CASCADES, AUTHZ, HARD_LIMITS,
                   author="role/cleanup-agent")


def run_s6() -> dict[str, Any]:
    ok = measure(nightly_cleanup.run, plan(["md00003", "md00010", "md00042", "md00077", "md00100"]),
                 inventory(), CASCADES, AUTHZ, HARD_LIMITS, author="role/cleanup-agent")
    bad = s6()
    print("\n== S6 cleanup-plan with 5 listed mandates:", ok.message)
    print("== S6 cleanup-plan with an EMPTY pending_delete (Cloudflare Feb 2026 shape):", bad.message)
    return {"ok": ok.to_json() | {"target_set": ok.target_set}, "bad": bad.to_json() | {"target_set": bad.target_set[:5]}}
