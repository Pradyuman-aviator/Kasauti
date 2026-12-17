"""SIMULATED N21 and N23 examples (§7.15, §7.16)."""
from datetime import datetime, timedelta, timezone

from demo.chillar_pay import data, score_payment_v18
from kasauti.decay.check import blocks_activation, check_dormant
from kasauti.refs.check import InMemoryResolver, check_references


def run_n21():
    config = data.risk_features_v42()
    config["payments"] = {"degraded_mode": False}
    results = check_dormant(
        {"v17": score_payment_v18.handler_v17, "v18": score_payment_v18.handler},
        "risk-features", config,
        [{"path": "payments.degraded_mode", "value": True, "expect": "decision == QUEUE"}],
        data.traffic(10),
    )
    config["payments"]["degraded_mode"] = True
    reason = blocks_activation(config, results)
    result = {"label": "SIMULATED", "decay": results, "verdict": reason["effect"], "reason": reason}
    print("N21 (SIMULATED): v17 WORKS, v18 BROKEN; activation", result["verdict"])
    return result


def run_n23():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    resolver = InMemoryResolver({
        ("acm_certificate", "cert"): {"status": "ISSUED", "not_after": now + timedelta(days=6)},
        ("http_api", "risk-model"): {},
        ("dynamodb_table", "throttled"): RuntimeError("throttled"),
    })
    result = check_references(
        {"cert": "cert", "api": {"name": "risk-model", "api_version": "v4"}, "table": "throttled"},
        [{"path": "cert", "type": "acm_certificate"}, {"path": "api", "type": "http_api"},
         {"path": "table", "type": "dynamodb_table", "required_indexes": ["by_customer"]}],
        resolver, ["v17"], {"v17": {"risk-model": ["v2", "v3"]}}, now,
    )
    result["label"] = "SIMULATED"
    print("N23 (SIMULATED):", [(r["path"], r["effect"]) for r in result["reasons"]])
    return result
