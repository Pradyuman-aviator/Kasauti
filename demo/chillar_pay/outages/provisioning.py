"""S8: a blank provisioning term defaults to one year, then deletion (SIMULATED).

Source postmortem: Google Cloud, May 2024, "Details of Google Cloud VMware
Engine (GCVE) incident affecting UniSuper". A parameter was left blank when the
private cloud was provisioned with an internal tool; the system applied a
default fixed term of one year, and at the end of that term deleted the cloud.

Here the lifecycle job reads `deployments.<name>.term`. A provisioning change
leaves `super-prod`'s term blank; the code defaults it to 365 days, so any
lifecycle check past day 365 schedules deletion.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

DEFAULT_TERM_DAYS = 365
DEPLOYMENTS = ["super-prod", "super-dr", "analytics", "batch"]
BLANKED = "super-prod"


def lifecycle(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    term = cfg["deployments"][event["deployment"]].get("term") or ""
    explicit = bool(term)
    if not term:
        days: int | None = DEFAULT_TERM_DAYS             # blank means "use the default"
    elif term == "perpetual":
        days = None
    else:
        days = int(term.rstrip("y")) * 365
    delete = days is not None and event["age_days"] >= days
    return {"action": "DELETE" if delete else "KEEP", "delete_after_days": days, "term_explicit": explicit}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": lifecycle(event, get_config("private-cloud"))}


def config_v1() -> dict[str, Any]:
    return {"deployments": {"super-prod": {"term": "perpetual", "nodes": 12},
                            "super-dr": {"term": "perpetual", "nodes": 6},
                            "analytics": {"term": "3y", "nodes": 4},
                            "batch": {"term": "5y", "nodes": 2}}}


def config_v2_blank_term(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or config_v1())
    v2["deployments"][BLANKED]["term"] = ""                  # left blank in the provisioning tool
    v2["deployments"][BLANKED]["nodes"] = 16                 # the change that was intended
    return v2


def traffic(n: int = 200, seed: int = 2024) -> list[dict[str, Any]]:
    """Daily lifecycle checks recorded over the deployments' lives."""
    rng = random.Random(seed)
    return [{"id": f"lc_{i:04d}", "deployment": rng.choice(DEPLOYMENTS), "age_days": rng.randint(30, 900)}
            for i in range(n)]
