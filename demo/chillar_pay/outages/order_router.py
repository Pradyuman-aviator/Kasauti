"""N11: a repurposed flag reactivates dead code on an old build (SIMULATED).

Source: SEC Administrative Proceeding 3-15570 (16 Oct 2013) on Knight Capital,
1 Aug 2012. New RLP code reused a flag that once enabled the retired "Power
Peg" logic; one of eight servers kept the old build, and on it the flag
switched Power Peg back on, sending child orders without tracking fills.

Here code v2 reads `legacy_router: true` as "route retail orders to RLP"; code
v1 still reads it as "Power Peg". Turning the flag on is the intended change
for v2 and is authorized; replay under v1 shows orders multiplied.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

POWER_PEG_REPEATS = 40      # the old loop never saw fills, so it kept sending


def handler_v1(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    cfg = get_config("router")
    if cfg["legacy_router"]:                           # dead since 2003, still compiled in
        return {"statusCode": 200, "body": {"route": "POWER_PEG", "child_orders": POWER_PEG_REPEATS,
                                            "shares_sent": event["quantity"] * POWER_PEG_REPEATS}}
    return {"statusCode": 200, "body": {"route": "SMART", "child_orders": 1, "shares_sent": event["quantity"]}}


def handler_v2(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    cfg = get_config("router")
    route = "RLP" if cfg["legacy_router"] and event["retail"] else "SMART"    # flag repurposed
    return {"statusCode": 200, "body": {"route": route, "child_orders": 1, "shares_sent": event["quantity"]}}


HANDLERS = {"v1 (1 of 8 hosts)": handler_v1, "v2": handler_v2}


def config_v1() -> dict[str, Any]:
    return {"legacy_router": False, "max_order_qty": 10_000}


def config_v2_flag_on(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or config_v1())
    v2["legacy_router"] = True
    return v2


CHANGE_REQUEST = {
    "id": "CR-RLP",
    "requester": "release manager",
    "intents": [{"id": "INT-RLP", "path": "legacy_router", "field": "$.route",
                 "transitions": [["SMART", "RLP"]], "authorized": True, "authorization": "RLP-GO-LIVE"}],
}


def traffic(n: int = 200, seed: int = 801) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"ord_{i:04d}", "symbol": rng.choice(["AAA", "BBB", "CCC"]),
             "quantity": rng.choice([100, 200, 500, 1000]), "retail": rng.random() < 0.4} for i in range(n)]
