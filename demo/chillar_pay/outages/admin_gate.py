"""N3: an auth flip widens admin rights to everyone (SIMULATED).

No single postmortem: a wildcard in an allowlist is a common access-control
regression (OWASP A01:2021 Broken Access Control). The access-policy edit
`admin_allow: ["ops-team"] -> ["*"]` looks like a tidy-up; replay shows support
staff gaining admin actions, which the security invariant forbids.
"""

from __future__ import annotations

import copy
from typing import Any

from kasauti.configaccess import get_config


def decide(event: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    allow = policy["admin_allow"]
    allowed = ("*" in allow or event["role"] in allow) and event["action"] in policy["admin_actions"]
    return {"admin_allowed": allowed, "reason": "policy"}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": decide(event, get_config("admin-gate"))}


def policy_v1() -> dict[str, Any]:
    return {"admin_allow": ["ops-team"], "admin_actions": ["refund_override", "limit_raise"]}


def policy_v2_wildcard(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or policy_v1())
    v2["admin_allow"] = ["*"]
    return v2
