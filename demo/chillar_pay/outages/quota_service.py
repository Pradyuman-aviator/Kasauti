"""S3: a blank policy row crashes only the new code version (SIMULATED).

Source postmortem: Google Cloud, 12 Jun 2025, "Multiple GCP and Google
Workspace products experiencing increased 503 errors" incident report. New
Service Control code for quota policy checks shipped without a feature flag;
a policy change with blank fields reached every region and the new code path
dereferenced a null value. Old binaries never read those fields.

Here code v1 checks the default limit only; code v2 (no flag) also reads
`policy.quota.limit`. One policy row arrives with a blank limit. Replay under v1
passes; replay under v2 crashes; Stage 1 replays under every live version.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

N_PROJECTS = 40


def handler_v1(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    policy = get_config("quota-policy")["policies"][event["project"]]
    return {"statusCode": 200, "body": {"allowed": event["used"] < policy["default_limit"]}}


def handler_v2(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    policy = get_config("quota-policy")["policies"][event["project"]]
    limit = policy["default_limit"]
    if "quota" in policy:                                  # new feature, no flag
        limit = min(limit, policy["quota"]["limit"])       # None here: TypeError
    return {"statusCode": 200, "body": {"allowed": event["used"] < limit}}


HANDLERS = {"v1": handler_v1, "v2": handler_v2}


def policy_v1() -> dict[str, Any]:
    rng = random.Random(612)
    policies = {}
    for i in range(N_PROJECTS):
        p: dict[str, Any] = {"default_limit": rng.choice([500, 1000, 2000])}
        if i % 4 == 0:
            p["quota"] = {"limit": p["default_limit"] * 2}
        policies[f"proj-{i:02d}"] = p
    return {"policies": policies}


BLANK_PROJECT = "proj-07"


def policy_v2_blank_row(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or policy_v1())
    v2["policies"][BLANK_PROJECT]["quota"] = {"limit": None}    # the blank field
    return v2


def traffic(n: int = 240, seed: int = 612) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"chk_{i:04d}", "project": f"proj-{rng.randrange(N_PROJECTS):02d}",
             "used": rng.randint(0, 2500)} for i in range(n)]
