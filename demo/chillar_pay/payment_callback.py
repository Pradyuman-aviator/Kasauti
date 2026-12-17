"""Chillar Pay `payment_callback`: credits the ledger when the PSP confirms a payment (SIMULATED).

The PSP delivers callbacks at least once. With `ledger.dedupe_window_s > 0`
the credit is written with a condition (one CREDIT per payment); with 0 the
dedupe is off and every delivery appends a new credit row: the latent bug
behind N18.
"""

from __future__ import annotations

from typing import Any

from kasauti import io
from kasauti.configaccess import get_config
from kasauti.sequences.store import ConditionalCheckFailed


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    cfg = get_config("ledger")
    ledger = io.table("ledger")
    pid = event["payment_id"]
    if cfg["dedupe_window_s"] > 0:
        try:
            ledger.put_item({"payment_id": pid, "entry_id": "CREDIT", "type": "CREDIT", "amount": event["amount"]},
                            condition="attribute_not_exists(payment_id)")
        except ConditionalCheckFailed:
            return {"statusCode": 200, "body": {"status": "duplicate_ignored"}}
    else:
        n = len([e for e in ledger.query(pid) if e["type"] == "CREDIT"]) + 1
        ledger.put_item({"payment_id": pid, "entry_id": f"CREDIT#{n}", "type": "CREDIT", "amount": event["amount"]})
    return {"statusCode": 200, "body": {"status": "credited"}}
