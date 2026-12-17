"""I06: a capacity-removal input takes out far more servers than intended (SIMULATED).

Source postmortem: AWS, 28 Feb 2017, "Summary of the Amazon S3 Service
Disruption in the Northern Virginia (US-EAST-1) Region"
(https://aws.amazon.com/message/41926/). An input to an established playbook
command was entered incorrectly; a larger set of servers was removed, including
the index and placement subsystems, which then needed a full restart.

Here the removal plan is a config profile. The intended plan removes 4 billing
hosts; the mistyped selector matches every subsystem.
"""

from __future__ import annotations

import copy
import fnmatch
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "capacity-removal"
FLEET = {"billing": 12, "index": 30, "placement": 18}
MIN_HOSTS = {"billing": 4, "index": 20, "placement": 12}


def _hosts() -> list[str]:
    return [f"s3-{sub}-{i:02d}" for sub, k in FLEET.items() for i in range(1, k + 1)]


def serve(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    removed = {h for h in _hosts() if any(fnmatch.fnmatch(h, pat) for pat in cfg["remove_hosts"])}
    sub = event["subsystem"]
    remaining = sum(1 for h in _hosts() if h.startswith(f"s3-{sub}-") and h not in removed)
    return {"served": remaining >= MIN_HOSTS[sub], "remaining_hosts": remaining, "min_hosts": MIN_HOSTS[sub]}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": serve(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    return {"remove_hosts": []}


def config_intended(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or config_v1())
    v2["remove_hosts"] = ["s3-billing-0[1-4]"]
    return v2


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    """The mistyped input: the subsystem part of the selector is lost."""
    v2 = copy.deepcopy(v1 or config_v1())
    v2["remove_hosts"] = ["s3-*-0[1-9]", "s3-*-1[0-9]"]
    return v2


def traffic(n: int = 200, seed: int = 228) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"s3_{i:04d}", "subsystem": rng.choice(list(FLEET)), "op": rng.choice(["GET", "PUT", "LIST"])}
            for i in range(n)]
