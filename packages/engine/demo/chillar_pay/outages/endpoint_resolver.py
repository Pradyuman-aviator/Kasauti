"""S7: an endpoint's DNS record set becomes empty (SIMULATED).

Source postmortem: AWS, 19-20 Oct 2025, "Summary of the Amazon DynamoDB Service
Disruption in the Northern Virginia (US-EAST-1) Region". A race between two DNS
Enactors let a cleanup delete the plan that was in effect, leaving the regional
DynamoDB endpoint with an empty DNS record; callers could not resolve it.

Here a stale cleanup applies a DNS plan in which `ddb.ap-south-1` has no records.
The contract says a record set is never empty.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

ENDPOINTS = ["ddb.ap-south-1", "s3.ap-south-1", "sqs.ap-south-1", "kms.ap-south-1"]
EMPTIED = "ddb.ap-south-1"


def resolve(event: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    records = plan["endpoints"][event["endpoint"]]["records"]
    if not records:
        return {"ok": False, "address": None, "record_count": 0}
    return {"ok": True, "address": records[event["n"] % len(records)], "record_count": len(records)}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": resolve(event, get_config("dns-plan"))}


def plan_v1() -> dict[str, Any]:
    return {"plan_generation": 1101,
            "endpoints": {ep: {"records": [f"10.{i}.0.{k}" for k in range(1, 5)]} for i, ep in enumerate(ENDPOINTS)}}


def plan_v2_emptied(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    """A delayed enactor's cleanup removed the active plan's records for one endpoint."""
    v2 = copy.deepcopy(v1 or plan_v1())
    v2["plan_generation"] = 1102
    v2["endpoints"][EMPTIED]["records"] = []
    return v2


def traffic(n: int = 200, seed: int = 1019) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"dns_{i:04d}", "endpoint": rng.choice(ENDPOINTS), "n": rng.randrange(1000)} for i in range(n)]
