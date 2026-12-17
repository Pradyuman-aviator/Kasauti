"""Chillar Pay `admin_authorizer`: may this role perform an admin action from this region? (SIMULATED)

Reads `access-policy.roles.<role> = {regions: [...], admin: bool}`. A region
list containing "*" means any region. N14 adds a `contractor` role with admin
rights from anywhere; no recorded request uses that role.
"""

from __future__ import annotations

from typing import Any

from kasauti.configaccess import get_config


def decide(req: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    rule = policy["roles"].get(req["role"])
    if rule is None:
        return {"admin_allowed": False, "reason": "unknown_role"}
    in_region = "*" in rule["regions"] or req["region"] in rule["regions"]
    allowed = bool(rule["admin"] and in_region and req["action"] in policy["admin_actions"])
    return {"admin_allowed": allowed, "reason": "policy"}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": decide(event, get_config("access-policy"))}


def policy_v1() -> dict[str, Any]:
    return {"admin_actions": ["refund_override", "limit_raise"],
            "roles": {"ops-team": {"regions": ["IN"], "admin": True},
                      "support": {"regions": ["IN"], "admin": False}}}


def policy_v2_contractor() -> dict[str, Any]:
    p = policy_v1()
    p["roles"]["contractor"] = {"regions": ["*"], "admin": True}
    return p


def recorded_traffic(n: int = 400) -> list[dict[str, Any]]:
    out = []
    for i in range(n):
        role = ["ops-team", "support"][i % 2]
        out.append({"id": f"adm_{i:04d}", "role": role, "region": ["IN", "IN", "SG"][i % 3],
                    "action": ["refund_override", "limit_raise", "view_ledger"][i % 3]})
    return out
