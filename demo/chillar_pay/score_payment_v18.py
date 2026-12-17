"""SIMULATED dormant payment branch before and after a refactor (§7.15).

The v17 handler queues payments. The v18 handler uses a removed queue key.
Normal scoring is copied from score_payment to preserve the versioned demo.
"""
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


def handler_v17(event, context=None):
    config = get_config("risk-features")
    if config.get("payments", {}).get("degraded_mode"):
        return {"statusCode": 200, "body": {"decision": "QUEUE"}}
    return {"statusCode": 200, "body": decide(event, config)}


def handler(event, context=None):
    config = get_config("risk-features")
    if config.get("payments", {}).get("degraded_mode"):
        # Refactor regression: the dormant path now expects a removed key.
        queue = config["payments"]["removed_queue"]
        return {"statusCode": 200, "body": {"decision": "QUEUE", "queue": queue}}
    return {"statusCode": 200, "body": decide(event, config)}

