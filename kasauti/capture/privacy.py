"""Pseudonymize explicitly selected IDs in synthetic Chillar Pay JSON."""

from __future__ import annotations

import hmac
import json
from collections.abc import Collection
from typing import Any

_DEMO_IDS = frozenset({"payment_id", "quote_id", "mandate_id", "merchant_id"})


def pseudonymize_payload(
    payload: Any,
    *,
    key: bytes,
    extra_identifier_fields: Collection[str] = (),
) -> Any:
    """Copy JSON containers and replace selected string IDs using a capture key.

    This preserves field names, containers, and scalar types. Use the same key
    across related synthetic requests and responses to preserve ID equality.
    Fields outside this explicit list pass through.
    """
    if not isinstance(key, bytes) or len(key) < 32:
        raise ValueError("capture pseudonymization key must contain at least 32 bytes")
    if isinstance(extra_identifier_fields, str):
        raise TypeError("extra_identifier_fields must be a collection of field names")
    fields = _DEMO_IDS.union(extra_identifier_fields)

    def token(field: str, value: str) -> str:
        if field == "quote_id" and value.startswith("q_"):
            return "q_" + token("payment_id", value[2:])
        message = json.dumps([field, value], separators=(",", ":")).encode("utf-8")
        return hmac.digest(key, message, "sha256").hex()

    def visit(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                field: replace(field, child) if field in fields else visit(child)
                for field, child in value.items()
            }
        if isinstance(value, list):
            return [visit(child) for child in value]
        return value

    def replace(field: str, value: Any) -> Any:
        if value is None:
            return value
        if isinstance(value, str):
            return token(field, value)
        if isinstance(value, list):
            return [replace(field, child) for child in value]
        raise TypeError(f"identifier field {field!r} must contain strings or nulls")

    return visit(payload)
