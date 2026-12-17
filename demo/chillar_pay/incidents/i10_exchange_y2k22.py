"""I10: a date-shaped definition version overflows a signed 32-bit field (SIMULATED).

Source: Microsoft Exchange Team, 1 Jan 2022, "Email Stuck in Exchange
On-premises Transport Queues"
(https://techcommunity.microsoft.com/blog/exchange/email-stuck-in-exchange-on-premises-transport-queues/3049447).
The FIP-FS malware engine's signature version encodes the date (yyMMddNNNN).
Version 2201010001 does not fit in a signed int32; the scan engine failed to
load and mail stayed in the transport queues.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "malware-definitions"
INT32_MAX = 2**31 - 1


def _as_int32(text: str) -> int:
    value = int(text)
    if value > INT32_MAX:
        raise OverflowError(f'Can\'t convert "{text}" to long')
    return value


def scan(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    _as_int32(cfg["engine"]["signature_version"])
    return {"delivered": True, "malware": event["attachment"] == "eicar.com"}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": scan(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    return {"engine": {"name": "fip-fs", "signature_version": "2112310004"}}


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or config_v1())
    v2["engine"]["signature_version"] = "2201010001"
    return v2


def traffic(n: int = 200, seed: int = 2022) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"mail_{i:04d}", "attachment": rng.choice(["none", "invoice.pdf", "eicar.com", "pic.png"])}
            for i in range(n)]
