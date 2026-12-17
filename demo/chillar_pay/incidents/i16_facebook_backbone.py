"""I16 (LIMITATION): a maintenance command disconnects the backbone; DNS withdraws itself as designed (SIMULATED).

Source postmortem: Facebook (Meta), 4 Oct 2021, "More details about the October
4 outage" (https://engineering.fb.com/2021/10/05/networking-traffic/outage-details/).
During routine maintenance a command meant to assess backbone capacity took
down all backbone connections; an audit tool's bug failed to stop it. DNS
servers, unable to reach the data centres, withdrew their BGP advertisements,
exactly as designed, and Facebook disappeared from the internet.

Why Kasauti misses it: the change was a command, not a config deployment; and
even if the maintenance parameters were a gated profile, the DNS handler does
not read them. Its behaviour depends on live backbone reachability, which
replay serves from the recorded dependency tape (reachable at record time).
Replay is identical: PASS. Expected verdict: PASS, a miss.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "backbone-maintenance"


def answer(event: dict[str, Any], dns_cfg: dict[str, Any]) -> dict[str, Any]:
    healthy = event["tape"]["backbone_reachable"]              # dependency response recorded in production
    advertise = healthy or not dns_cfg["withdraw_when_unhealthy"]
    return {"answered": advertise, "address": "157.240.0.35" if advertise else None}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    get_config(PROFILE)                                         # read for the audit trail, not used in the answer
    return {"statusCode": 200, "body": answer(event, {"withdraw_when_unhealthy": True})}


def config_v1() -> dict[str, Any]:
    return {"capacity_assessment": {"enabled": False, "scope": []}}


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or config_v1())
    v2["capacity_assessment"] = {"enabled": True, "scope": ["global-backbone"]}
    return v2


def traffic(n: int = 200, seed: int = 1004) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    names = ["facebook.com", "instagram.com", "whatsapp.net", "graph.facebook.com"]
    return [{"id": f"dns_{i:04d}", "qname": rng.choice(names), "tape": {"backbone_reachable": True}}
            for i in range(n)]
