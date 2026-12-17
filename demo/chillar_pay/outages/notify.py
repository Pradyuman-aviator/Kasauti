"""N5: a duplicated SMS provider doubles every outbound call (SIMULATED).

No single postmortem: side-effect amplification by a duplicated list entry
(a merge that appends a block twice) is the shape of many "every customer got
the message twice" incidents. Replay records the outbound calls each request
would make; a count comparator on them catches the 2x.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config


def notify(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    calls = [{"provider": ch["provider"], "kind": ch["kind"], "to": event["customer"]}
             for ch in cfg["channels"] if ch["kind"] in event["prefs"]]
    return {"notified": bool(calls), "outbound_calls": calls}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": notify(event, get_config("notify"))}


def config_v1() -> dict[str, Any]:
    return {"channels": [{"kind": "sms", "provider": "smsgate"}, {"kind": "email", "provider": "mailr"}]}


def config_v2_duplicate_sms(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or config_v1())
    v2["channels"].append({"kind": "sms", "provider": "smsgate-backup"})   # meant as failover, not fan-out
    return v2


def traffic(n: int = 200, seed: int = 55) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    prefs = [["sms"], ["email"], ["sms", "email"]]
    return [{"id": f"n_{i:04d}", "customer": f"c_{rng.randrange(10_000):05d}", "prefs": rng.choice(prefs)}
            for i in range(n)]
