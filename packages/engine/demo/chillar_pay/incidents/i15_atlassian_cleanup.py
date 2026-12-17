"""I15: an app-removal list carries site IDs, so whole sites are deleted (SIMULATED).

Source postmortem: Atlassian, Apr 2022, "Post-Incident Review on the Atlassian
April 2022 outage" (https://www.atlassian.com/engineering/post-incident-review-april-2022-outage).
A script removing the legacy Insight app was given the IDs of entire cloud
sites instead of app IDs. The script accepted either kind and deleted what it
was given; sites of about 400 customers were deleted.

Here the cleanup list is a config profile and the handler resolves each ID to
what it names. The change request declares the intended effect (the legacy app
becomes unavailable); the contract's data-loss invariant forbids a cleanup from
taking a whole site away.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "app-cleanup"
SITES = [f"site-{k:03d}" for k in range(30)]
LEGACY_APP = {s: f"app-insight-{s[-3:]}" for s in SITES[:10]}          # 10 sites still have the legacy app

CHANGE_REQUEST = {
    "id": "CR-cleanup-insight", "author": "platform-team",
    "intents": [{"id": "remove-legacy-insight", "field": "$.available", "transitions": [[True, False]],
                 "authorized": True, "authorization": "app-owner sign-off", "max_share": 1.0}],
}


def request_class(req: dict[str, Any]) -> str:
    return str(req["app"])


def open_app(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    ids = set(cfg["delete_ids"])
    if event["site"] in ids:
        return {"available": False, "removed": "site"}
    if event["app"] == "insight-legacy" and LEGACY_APP.get(event["site"]) in ids:
        return {"available": False, "removed": "app"}
    return {"available": True, "removed": None}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": open_app(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    return {"delete_ids": []}


def config_intended(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or config_v1())
    v2["delete_ids"] = sorted(LEGACY_APP.values())
    return v2


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    """The list handed over holds the sites' IDs, not the apps' IDs."""
    v2 = copy.deepcopy(v1 or config_v1())
    v2["delete_ids"] = sorted(LEGACY_APP)
    return v2


def traffic(n: int = 300, seed: int = 405) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    out = []
    for i in range(n):
        site = rng.choice(SITES)
        apps = ["jira", "confluence"] + (["insight-legacy"] if site in LEGACY_APP else [])
        out.append({"id": f"req_{i:04d}", "site": site, "app": rng.choice(apps)})
    return out
