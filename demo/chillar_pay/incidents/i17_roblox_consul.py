"""I17 (LIMITATION): enabling a feature changes contention under load, not any single reply (SIMULATED).

Source postmortem: Roblox, Oct 28-31 2021, "Roblox Return to Service 10/28-10/31 2021"
(https://about.roblox.com/newsroom/2022/01/roblox-return-to-service-10-28-10-31-2021).
Roblox enabled Consul's new streaming feature. Under very high read and write
load, streaming caused contention, and a pathological BoltDB freelist
behaviour degraded Consul; the outage lasted 73 hours.

Why Kasauti misses it: with streaming on or off, each recorded service-discovery
lookup returns the same answer. The failure needs concurrency, sustained load
and on-disk state growing over time; single-request replay sees none of that,
and the declared fault plans do not model it. Expected verdict: PASS, a miss.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "consul-client"
CATALOG = {"matchmaking": ["10.1.0.4", "10.1.0.5"], "assets": ["10.2.0.9"], "chat": ["10.3.0.2", "10.3.0.3"]}


def lookup(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    # The flag only chooses how the client watches the catalog; the answer is the same either way.
    _transport = "streaming" if cfg["consul"]["use_streaming"] else "blocking-query"
    return {"found": True, "nodes": CATALOG[event["service"]]}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": lookup(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    return {"consul": {"use_streaming": False}}


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or config_v1())
    v2["consul"]["use_streaming"] = True
    return v2


def traffic(n: int = 200, seed: int = 1028) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"sd_{i:04d}", "service": rng.choice(list(CATALOG))} for i in range(n)]
