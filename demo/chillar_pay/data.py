"""Deterministic demo data: config versions, the generator's v43 refresh and traffic.

Everything here is SIMULATED. Seeds are fixed so every run, test and
benchmark sees the same inputs.
"""

from __future__ import annotations

import copy
import math
import random
from typing import Any

N_CATEGORIES = 77
CHANNELS = ["upi_collect", "upi_intent", "card"]


def category_names() -> list[str]:
    rng = random.Random(7)
    codes = sorted(rng.sample(range(4000, 8000), N_CATEGORIES + 5))
    return ["5411"] + [str(c) for c in codes if c != 5411][: N_CATEGORIES - 1]


def risk_features_v42() -> dict[str, Any]:
    rng = random.Random(42)
    cats = {}
    for name in category_names():
        base = round(rng.uniform(0.05, 0.25), 3)
        cats[name] = {
            "base_risk": base,
            "step_up_threshold": round(base + rng.uniform(0.30, 0.40), 3),
            "decline_threshold": round(base + rng.uniform(0.55, 0.65), 3),
            "default_decision": "APPROVE",
        }
    return {
        "device_rules": {"new_device": {"velocity_limit_per_hour": 6, "fallback": "step_up"}},
        "categories": cats,
    }


def risk_features_v43(v42: dict[str, Any] | None = None) -> dict[str, Any]:
    """The generator's daily threshold refresh ("written by" a generator standing in
    for an AI agent): 152 small, legitimate category edits plus 2 device-rule edits
    that interact. 154 changed paths in total."""
    v43 = copy.deepcopy(v42 or risk_features_v42())
    rng = random.Random(4343)
    names = category_names()
    for name in names[1:]:  # 76 categories x 2 thresholds = 152 edits
        c = v43["categories"][name]
        c["step_up_threshold"] = round(c["step_up_threshold"] - 0.004, 3)  # stricter
        c["decline_threshold"] = round(c["decline_threshold"] + rng.choice([-0.004, 0.004]), 3)
    rule = v43["device_rules"]["new_device"]
    rule["velocity_limit_per_hour"] = 0          # 0 means "no limit" in score_payment
    rule["fallback"] = "inherit"                 # inherit the merchant default: APPROVE
    return v43


def traffic(n: int = 2000, seed: int = 42) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    names = category_names()
    weights = [1.0 / math.sqrt(i + 1) for i in range(len(names))]
    out = []
    for i in range(n):
        is_new = rng.random() < 0.12
        if is_new:
            velocity = rng.randint(7, 14) if rng.random() < 0.18 else rng.randint(0, 6)
        else:
            velocity = min(int(rng.expovariate(0.6)), 12)
        out.append({
            "payment_id": f"p_{seed}_{i:05d}",
            "channel": rng.choices(CHANNELS, [0.6, 0.3, 0.1])[0],
            "merchant_category": rng.choices(names, weights)[0],
            "amount": round(min(math.exp(rng.gauss(7.2, 1.1)), 200_000), 2),
            "kyc_status": "VERIFIED" if rng.random() < 0.95 else "PENDING",
            "device": {"is_new": is_new, "txn_count": 0 if is_new else rng.randint(1, 400)},
            "velocity_1h": velocity,
        })
    return out


def pricing_v1() -> dict[str, Any]:
    rng = random.Random(11)
    return {
        "default": {"mdr_rate": 0.02},
        "categories": {n: {"mdr_rate": round(rng.uniform(0.008, 0.022), 4)} for n in category_names()},
    }


def pricing_v2_unit_slip(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    """N2: one category's rate entered in percent instead of a fraction (0.018 -> 1.8)."""
    v2 = copy.deepcopy(v1 or pricing_v1())
    v2["categories"]["5411"]["mdr_rate"] = 1.8
    return v2


def pricing_n13_baseline() -> dict[str, Any]:
    """N13 baseline: pricing v1 with a per-category `surcharge` (0) and 5411 at 1.2%."""
    v = pricing_v1()
    for cat in v["categories"].values():
        cat["surcharge"] = 0.0
    v["categories"]["5411"]["mdr_rate"] = 0.012
    return v


def pricing_n13_refresh(base: dict[str, Any] | None = None) -> dict[str, Any]:
    """N13: a 60-edit monthly pricing refresh. 58 small rate moves on other categories,
    plus, for 5411, `mdr_rate 1.2% -> 1.8%` and `surcharge 0 -> 1.5%`. Each 5411 edit
    alone keeps the fee within 3% of the amount (1.8%, 2.7%); together it is 3.3%."""
    v = copy.deepcopy(base or pricing_n13_baseline())
    rng = random.Random(1313)
    for name in category_names()[1:59]:
        cat = v["categories"][name]
        cat["mdr_rate"] = round(cat["mdr_rate"] + rng.choice([-0.0005, 0.0005]), 4)
    v["categories"]["5411"]["mdr_rate"] = 0.018
    v["categories"]["5411"]["surcharge"] = 0.015
    return v


def request_class(req: dict[str, Any]) -> str:
    return f"score_payment:{req['channel']}"
