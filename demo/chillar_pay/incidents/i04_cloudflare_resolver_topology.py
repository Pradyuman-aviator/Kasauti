"""I04: a dormant topology entry later withdraws the resolver's prefixes (SIMULATED).

Source postmortem: Cloudflare, 14 Jul 2025, "Cloudflare 1.1.1.1 incident on
July 14, 2025" (https://blog.cloudflare.com/cloudflare-1-1-1-1-incident-on-july-14-2025).
A 6 June change to the service topology of a not-yet-live Data Localization
Suite service wrongly included the 1.1.1.1 prefixes; it changed nothing. On
14 July a second change (attaching an offline test location to that service)
refreshed the topology, and the resolver prefixes were withdrawn everywhere
except that one offline location.

Two changes, two verdicts: the 6 June change replays identically (Kasauti
PASSes it: a miss), the 14 July change is BLOCKED.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "service-topology"
LOCATIONS = ["BOM", "DEL", "SIN", "FRA", "IAD", "LHR", "NRT", "SYD"]
RESOLVER = ["1.1.1.0/24", "1.0.0.0/24"]
OTHER = ["104.16.0.0/24", "172.64.0.0/24"]


def advertising_locations(prefix: str, cfg: dict[str, Any]) -> list[str]:
    """Compile the topology: a prefix is served by the most specific live service that lists it."""
    owners = [s for s in cfg["services"].values() if prefix in s["prefixes"] and s["locations"]]
    if not owners:
        return []
    chosen = min(owners, key=lambda s: len(s["locations"]))          # most specific topology wins
    return sorted(chosen["locations"])


def decide(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    locs = advertising_locations(event["prefix"], cfg)
    return {"advertised": event["location"] in locs, "advertising_locations": len(locs)}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": decide(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    return {"services": {"resolver": {"prefixes": list(RESOLVER), "locations": list(LOCATIONS)},
                         "cdn": {"prefixes": list(OTHER), "locations": list(LOCATIONS)},
                         "dls-preprod": {"prefixes": [], "locations": []}}}


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    """6 June: the pre-production DLS service is given the resolver prefixes by mistake. Not live yet."""
    v2 = copy.deepcopy(v1 or config_v1())
    v2["services"]["dls-preprod"]["prefixes"] = list(RESOLVER)
    return v2


def config_v3(v2: dict[str, Any] | None = None) -> dict[str, Any]:
    """14 July: attach one offline test location to the DLS service; the topology refresh does the rest."""
    v3 = copy.deepcopy(v2 or config_v2())
    v3["services"]["dls-preprod"]["locations"] = ["TEST-OFFLINE"]
    return v3


def traffic(n: int = 200, seed: int = 714) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"adv_{i:04d}", "prefix": rng.choice(RESOLVER + OTHER), "location": rng.choice(LOCATIONS)}
            for i in range(n)]
