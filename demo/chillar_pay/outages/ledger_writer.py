"""N4: the response is identical but the write loses its condition (SIMULATED).

No single postmortem: a conditional write turned into a blind overwrite is the
lost-update pattern behind many double-credit and stale-balance incidents
(e.g. DynamoDB's guidance on condition expressions for optimistic locking).
Replay is side-effect free, so the handler reports the write it intends
(table, key, condition) instead of performing it; the contract compares the
intents, not only the reply the caller sees.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config


def post_entry(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    entry_id = f"le_{event['payment_id']}"
    condition = "attribute_not_exists(entry_id)" if cfg["write_mode"] == "conditional" else None
    intents = [{"table": "ledger", "op": "put", "key_attr": "entry_id", "condition": condition}]
    return {"status": "accepted", "entry_id": entry_id, "write_intents": intents,
            "unconditional_writes": sum(1 for i in intents if i["condition"] is None)}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": post_entry(event, get_config("ledger"))}


def config_v1() -> dict[str, Any]:
    return {"write_mode": "conditional", "batch_size": 25}


def config_v2_overwrite(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or config_v1())
    v2["write_mode"] = "overwrite"            # "faster: no condition check"
    return v2


def traffic(n: int = 200, seed: int = 404) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"w_{i:04d}", "payment_id": f"p_{i:05d}", "amount": round(rng.uniform(10, 5000), 2)}
            for i in range(n)]
