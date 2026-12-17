"""I02: automation cuts a service's quota to zero (SIMULATED).

Source postmortem: Google Cloud, 14 Dec 2020, incident 20013
(https://status.cloud.google.com/incident/zall/20013). During a migration of the
User ID Service to a new quota system, the old system kept reporting the
service's usage as zero; after a grace period automation cut its quota, and
authentication requests failed across Google services.

Here the quota file is a config profile: the automation's output sets the ID
service's write quota to 0; logins that must write a session record fail.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "storage-quota"


def authenticate(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    quota = cfg["quotas"]["user-id-service"]["writes_per_s"]
    if event["needs_write"] and quota <= 0:
        return {"result": "REJECTED", "error": "QUOTA_EXHAUSTED"}
    return {"result": "OK", "error": None}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": authenticate(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    return {"quotas": {"user-id-service": {"writes_per_s": 120_000, "reported_usage": 0},
                       "photos-service": {"writes_per_s": 40_000, "reported_usage": 31_000}}}


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    """Grace period over: automation sizes the quota to the (wrongly) reported usage of 0."""
    v2 = copy.deepcopy(v1 or config_v1())
    v2["quotas"]["user-id-service"]["writes_per_s"] = 0
    return v2


def traffic(n: int = 200, seed: int = 1214) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"auth_{i:04d}", "user": f"u{rng.randrange(10**6)}", "needs_write": rng.random() < 0.7}
            for i in range(n)]
