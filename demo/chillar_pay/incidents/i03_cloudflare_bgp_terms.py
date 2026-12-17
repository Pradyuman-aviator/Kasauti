"""I03: reordered policy terms withdraw a critical set of prefixes (SIMULATED).

Source postmortem: Cloudflare, 21 Jun 2022, "Cloudflare outage on June 21, 2022"
(https://blog.cloudflare.com/cloudflare-outage-on-june-21-2022/). A change to
prefix advertisement policy on the newer (MCP) data centres reordered terms,
and a critical subset of site-local prefixes was withdrawn in 19 data centres.

The advertisement policy is evaluated first-match. The change adds communities
to site-local prefixes and, in the same diff, moves the catch-all reject above
the site-local term. A "request" is one prefix the evaluator decides on.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "prefix-policy"
CLASSES = ["anycast", "site-local", "disabled"]


def decide(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    for term in cfg["terms"]:
        if term["match"] in ("*", event["prefix_class"]):
            return {"advertised": term["action"] == "accept", "term": term["name"],
                    "communities": term.get("communities", [])}
    return {"advertised": False, "term": None, "communities": []}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": decide(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    return {"terms": [{"name": "ADV-ANYCAST", "match": "anycast", "action": "accept"},
                      {"name": "ADV-SITE-LOCAL", "match": "site-local", "action": "accept"},
                      {"name": "REJECT-DISABLED", "match": "disabled", "action": "reject"},
                      {"name": "REJECT-THE-REST", "match": "*", "action": "reject"}]}


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    """Add informational communities to site-local; the reorder puts REJECT-THE-REST above it."""
    v2 = copy.deepcopy(v1 or config_v1())
    terms = {t["name"]: t for t in v2["terms"]}
    terms["ADV-SITE-LOCAL"]["communities"] = ["13335:10014"]
    v2["terms"] = [terms["ADV-ANYCAST"], terms["REJECT-DISABLED"], terms["REJECT-THE-REST"], terms["ADV-SITE-LOCAL"]]
    return v2


def traffic(n: int = 200, seed: int = 621) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"pfx_{i:04d}", "prefix": f"104.{rng.randrange(16, 32)}.{rng.randrange(256)}.0/24",
             "prefix_class": rng.choice(CLASSES)} for i in range(n)]
