"""I01: a valid customer setting trips a latent bug in shared edge code (SIMULATED).

Source postmortem: Fastly, 8 Jun 2021, "Summary of June 8 outage"
(https://www.fastly.com/blog/summary-of-june-8-outage). A software deploy on
12 May introduced a bug; on 8 June one customer pushed a valid configuration
change that triggered it, and 85% of the network returned errors.

Fastly did not publish the exact setting, so the trigger here is invented: a
`vary_on` list ending in the documented wildcard "*". The edge compiles every
service's config together (one shared process), so one service's setting fails
requests for all of them.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "edge-services"
SERVICES = ["shop.example", "news.example", "bank.example", "video.example", "docs.example"]


def _compile(service: dict[str, Any]) -> list[str]:
    vary = list(service.get("vary_on", []))
    if "*" in vary:                       # latent bug from the May build: reads the entry after "*"
        vary[vary.index("*")] = vary[vary.index("*") + 1] + "*"
    return vary


def serve(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    compiled = {host: _compile(svc) for host, svc in cfg["services"].items()}   # whole bundle per worker
    svc = cfg["services"][event["host"]]
    return {"served": True, "origin": svc["origin"], "cache_key_headers": len(compiled[event["host"]])}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": serve(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    return {"services": {h: {"origin": f"origin.{h}", "vary_on": ["accept-encoding"]} for h in SERVICES}}


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    """One customer adds the wildcard at the end of their list: valid per the docs."""
    v2 = copy.deepcopy(v1 or config_v1())
    v2["services"]["video.example"]["vary_on"] = ["accept-encoding", "*"]
    return v2


def traffic(n: int = 200, seed: int = 608) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"edge_{i:04d}", "host": rng.choice(SERVICES), "path": f"/p/{rng.randrange(500)}"} for i in range(n)]
