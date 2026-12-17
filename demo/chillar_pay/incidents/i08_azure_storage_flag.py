"""I08: a performance flag meant for one front-end is switched on for another (SIMULATED).

Source postmortem: Microsoft Azure, 18-19 Nov 2014, "Final Root Cause Analysis
and Improvement Areas: Nov 18 Azure Storage Service Interruption"
(https://azure.microsoft.com/en-us/blog/final-root-cause-analysis-and-improvement-areas-nov-18-azure-storage-service-interruption/).
A CPU optimisation was shipped disabled behind a configuration switch and
validated on Table Front-Ends. The switch was enabled for Blob Front-Ends too,
across production at once, and a bug sent them into an infinite loop.

Assumption, stated: an infinite loop never returns, so the toy carries an
iteration guard standing in for the replay sandbox's per-request timeout.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "frontend-flags"
LOOP_GUARD = 10_000


class RequestTimeout(RuntimeError):
    pass


def _cached_lookup(event: dict[str, Any]) -> int:
    """The optimised path. For blob requests the continuation token never advances."""
    token, steps = 0, 0
    while token < event["pages"]:
        steps += 1
        if steps > LOOP_GUARD:
            raise RequestTimeout("request exceeded the sandbox time limit")
        token += 1 if event["kind"] == "table" else 0
    return steps


def serve(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    if event["kind"] in cfg["cache_optimisation"]["enabled_for"]:
        _cached_lookup(event)
    return {"status": "OK", "kind": event["kind"]}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": serve(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    return {"cache_optimisation": {"enabled_for": ["table"]}}


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or config_v1())
    v2["cache_optimisation"]["enabled_for"] = ["table", "blob"]
    return v2


def traffic(n: int = 200, seed: int = 1118) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"st_{i:04d}", "kind": rng.choice(["table", "blob", "queue"]), "pages": rng.randint(1, 5)}
            for i in range(n)]
