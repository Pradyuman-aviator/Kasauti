"""I11: an abuse block meant for one bucket disables the whole gateway (SIMULATED).

Source postmortem: Cloudflare, 6 Feb 2025, "Cloudflare incident on February 6,
2025" (https://blog.cloudflare.com/cloudflare-incident-on-february-6-2025/).
Remediating a phishing report, an operator's action disabled the entire R2
Gateway service instead of the one endpoint; R2 and dependent services were
unavailable for 59 minutes.

The block list is a config profile. Blocking abusive content is a standing,
authorized kind of change, bounded by share: the contract permits
served true -> false on at most 2% of requests. The scoped block passes; the
service-wide one is BLOCKED by that bound.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "abuse-blocks"
PHISHING = "pub-7f3a.r2.dev"


def serve(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    for block in cfg["blocks"]:
        if (block["scope"] == "service" and block["target"] == "r2-gateway") or \
           (block["scope"] == "bucket" and block["target"] == event["bucket"]):
            return {"served": False, "block": block["target"]}
    return {"served": True, "block": None}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": serve(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    return {"blocks": []}


def config_intended(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or config_v1())
    v2["blocks"].append({"scope": "bucket", "target": PHISHING})
    return v2


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or config_v1())
    v2["blocks"].append({"scope": "service", "target": "r2-gateway"})
    return v2


def traffic(n: int = 200, seed: int = 206) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    buckets = [f"pub-{k:04x}.r2.dev" for k in range(40)]
    out = []
    for i in range(n):
        bucket = PHISHING if i % 100 == 7 else rng.choice(buckets)     # 1% of recorded requests hit it
        out.append({"id": f"r2_{i:04d}", "bucket": bucket, "key": f"obj/{rng.randrange(10**4)}"})
    return out
