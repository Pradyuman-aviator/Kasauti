"""I05: a signing key still in use is removed from the published key set (SIMULATED).

Source: Microsoft Azure status history, 15 Mar 2021, tracking ID LN01-P8Z
("Authentication errors across multiple Microsoft services",
https://azure.status.microsoft/en-us/status/history/). Automation rotating the
keys Azure AD uses for OpenID removed a key that was marked for retention (a bug
ignored the "retain" state). Once the metadata changed, applications stopped
trusting tokens signed with that key.

Here the published key set is the config; recorded traffic includes tokens
still signed with the retained key.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "signing-keys"


def validate(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    kids = {k["kid"] for k in cfg["keys"]}
    ok = event["kid"] in kids
    return {"valid": ok, "error": None if ok else "AADSTS: key not found"}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": validate(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    return {"keys": [{"kid": "k-2020-11", "state": "retain"}, {"kid": "k-2021-03", "state": "active"}]}


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    """Cleanup ignores state=retain and drops the older key."""
    v2 = copy.deepcopy(v1 or config_v1())
    v2["keys"] = [k for k in v2["keys"] if k["kid"] != "k-2020-11"]
    return v2


def traffic(n: int = 200, seed: int = 315) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"tok_{i:04d}", "app": rng.choice(["teams", "portal", "outlook", "third-party"]),
             "kid": "k-2020-11" if rng.random() < 0.35 else "k-2021-03"} for i in range(n)]
