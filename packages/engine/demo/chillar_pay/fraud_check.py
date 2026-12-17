"""Chillar Pay `fraud_check`: asks the risk model, with two layers of retries (SIMULATED).

The SDK retries each call 3 times; the application loop makes
`resilience.risk_model.attempts` attempts on top. Layers multiply: N19 moves
the app attempts 1 -> 3, so a timing-out risk model gets 9 calls per request.
On failure the service must fail safe (QUEUE), never APPROVE.
"""

from __future__ import annotations

from typing import Any

from kasauti import io
from kasauti.configaccess import get_config

SDK_ATTEMPTS = 3
RETRYABLE = (io.DependencyTimeout, io.DependencyThrottled, io.DependencyUnavailable)


def _risk_model(score_hint: float) -> dict[str, Any]:
    return {"risk": score_hint}


def _sdk_call(event: dict[str, Any], timeout_ms: int) -> dict[str, Any]:
    last: Exception | None = None
    for _ in range(SDK_ATTEMPTS):
        try:
            return io.call("risk-model", lambda: _risk_model(event.get("score_hint", 0.1)), timeout_ms)
        except RETRYABLE as exc:
            last = exc
    raise last or io.DependencyTimeout("risk-model")


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    cfg = get_config("resilience")["risk_model"]
    for attempt in range(cfg["attempts"]):
        try:
            risk = _sdk_call(event, cfg["timeout_ms"])["risk"]
            return {"statusCode": 200, "body": {"decision": "DECLINE" if risk > 0.7 else "APPROVE"}}
        except RETRYABLE:
            io.sleep_ms(cfg["backoff_ms"] * (2 ** attempt))
    return {"statusCode": 200, "body": {"decision": "QUEUE"}}
