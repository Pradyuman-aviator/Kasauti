"""Chillar Pay `score_payment`: a fictional UPI risk-scoring Lambda (SIMULATED).

Order of guards matters (design doc §7.4, v0.4.1):
1. KYC guard first: a payment from an unverified KYC customer is declined
   before any device rule runs.
2. New devices: the velocity check declines above the hourly limit, but it
   skips itself when the limit is falsy, so 0 means "no limit" (the latent
   bug). A new device that isn't declined gets its `fallback`: `step_up`, or
   `inherit`, which uses the merchant category's default decision.
3. Known devices: risk-score thresholds per merchant category.
"""

from __future__ import annotations

from typing import Any

from kasauti.configaccess import get_config


def risk_score(req: dict[str, Any], cat: dict[str, Any]) -> float:
    score = (
        cat["base_risk"]
        + min(req["amount"], 200_000) / 200_000 * 0.5
        + req["velocity_1h"] * 0.03
        + (0.1 if req["device"]["is_new"] else 0.0)
    )
    return round(min(score, 1.0), 4)


def decide(req: dict[str, Any], rf: dict[str, Any]) -> dict[str, Any]:
    cat = rf["categories"][req["merchant_category"]]
    score = risk_score(req, cat)

    if req["kyc_status"] != "VERIFIED":
        return {"decision": "DECLINE", "risk_score": score, "reason": "kyc_unverified"}

    if req["device"]["is_new"]:
        rule = rf["device_rules"]["new_device"]
        limit = rule["velocity_limit_per_hour"]
        if limit and req["velocity_1h"] > limit:  # 0 means "no limit": the latent bug
            return {"decision": "DECLINE", "risk_score": score, "reason": "new_device_velocity"}
        if rule["fallback"] == "step_up":
            return {"decision": "STEP_UP", "risk_score": score, "reason": "new_device_step_up"}
        return {"decision": cat["default_decision"], "risk_score": score, "reason": "new_device_inherit"}

    if score >= cat["decline_threshold"]:
        return {"decision": "DECLINE", "risk_score": score, "reason": "risk_decline"}
    if score >= cat["step_up_threshold"]:
        return {"decision": "STEP_UP", "risk_score": score, "reason": "risk_step_up"}
    return {"decision": "APPROVE", "risk_score": score, "reason": "risk_ok"}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    rf = get_config("risk-features")
    return {"statusCode": 200, "body": decide(event, rf)}
