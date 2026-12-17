"""I12: a killswitch on an "execute" rule crashes the older proxy only (SIMULATED).

Source postmortem: Cloudflare, 5 Dec 2025, "Cloudflare outage on December 5,
2025" (https://blog.cloudflare.com/5-december-2025-outage/). While changing
request-body handling, a team disabled an internal WAF testing tool through the
global configuration system with a killswitch. Killswitching a rule whose
action is "execute" had never happened before; the older FL1 proxy's Lua code
then indexed a missing result ("attempt to index field 'execute' (a nil
value)") and returned HTTP 500s. The newer FL2 proxy was not affected.

Replayed under both live proxy versions: FL1 BLOCKED, FL2 PASS. Replay under
FL2 alone would have passed it.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "waf-killswitch"


def _evaluate(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    for rule in cfg["rules"]:
        if rule["id"] in cfg["killswitch"]:
            results[rule["id"]] = {}                                    # skipped: no "execute" entry
        elif rule["action"] == "execute":
            results[rule["id"]] = {"execute": {"matched": event["path"].startswith(rule["prefix"])}}
        else:
            results[rule["id"]] = {"block": event["path"].startswith(rule["prefix"])}
    return results


def handler_fl1(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    cfg = get_config(PROFILE)
    results = _evaluate(event, cfg)
    matched = False
    for rule in cfg["rules"]:
        if rule["action"] == "execute":
            matched = matched or results[rule["id"]]["execute"]["matched"]   # KeyError when skipped
    return {"statusCode": 200, "body": {"action": "challenge" if matched else "pass"}}


def handler_fl2(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    cfg = get_config(PROFILE)
    results = _evaluate(event, cfg)
    matched = any(r.get("execute", {}).get("matched", False) for r in results.values())
    return {"statusCode": 200, "body": {"action": "challenge" if matched else "pass"}}


handler = handler_fl2
HANDLERS = {"FL1 (older proxy)": handler_fl1, "FL2": handler_fl2}


def config_v1() -> dict[str, Any]:
    return {"rules": [{"id": "managed-ruleset", "action": "execute", "prefix": "/wp-admin"},
                      {"id": "waf-test-tool", "action": "execute", "prefix": "/__waf_test"},
                      {"id": "block-env", "action": "block", "prefix": "/.env"}],
            "killswitch": []}


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or config_v1())
    v2["killswitch"] = ["waf-test-tool"]
    return v2


def traffic(n: int = 200, seed: int = 1205) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    paths = ["/", "/api/cart", "/wp-admin/login", "/static/app.js", "/.env", "/search"]
    return [{"id": f"fl_{i:04d}", "path": rng.choice(paths)} for i in range(n)]
