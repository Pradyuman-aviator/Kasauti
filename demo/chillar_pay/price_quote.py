"""Chillar Pay `price_quote`: merchant discount fee for a payment (SIMULATED).

Reads the `pricing` profile: `categories.<mcc>.mdr_rate` is a fraction
(0.018 = 1.8%). An optional `categories.<mcc>.surcharge` (also a fraction,
default 0) is added on top. Scenario N2 ships 1.8 instead of 0.018 for one
category; N13 raises both the rate and the surcharge of one category.
"""

from __future__ import annotations

from typing import Any

from kasauti.configaccess import get_config


def quote(req: dict[str, Any], pricing: dict[str, Any]) -> dict[str, Any]:
    cat = pricing["categories"].get(req["merchant_category"], pricing["default"])
    fee = round(req["amount"] * (cat["mdr_rate"] + cat.get("surcharge", 0.0)), 2)
    return {"quote_id": f"q_{req['payment_id']}", "fee": fee, "mdr_rate": cat["mdr_rate"]}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": quote(event, get_config("pricing"))}
