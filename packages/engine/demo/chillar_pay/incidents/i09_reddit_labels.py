"""I09: a renamed node label leaves a selector matching nothing (SIMULATED).

Source postmortem: Reddit, 14 Mar 2023, "You Broke Reddit: The Pi-Day Outage"
(https://www.reddit.com/r/RedditEng/comments/11xx5o0/you_broke_reddit_the_piday_outage/).
A Kubernetes 1.23 -> 1.24 upgrade removed the `node-role.kubernetes.io/master`
label in favour of `control-plane`. The Calico route reflector configuration
still selected nodes by the old label, matched none, and pod networking broke.

Assumption, stated: here node labels live in a gated config profile. At Reddit
they changed as a side effect of the upgrade, which no config gate would see.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "cluster-network"
OLD, NEW = "node-role.kubernetes.io/master", "node-role.kubernetes.io/control-plane"


def route(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    reflectors = [n["name"] for n in cfg["nodes"] if cfg["route_reflector_selector"] in n["labels"]]
    return {"reachable": bool(reflectors) or event["src"] == event["dst"], "route_reflectors": len(reflectors)}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": route(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    nodes = [{"name": f"cp-{i}", "labels": {OLD: ""}} for i in range(3)]
    nodes += [{"name": f"wk-{i}", "labels": {"node-role.kubernetes.io/worker": ""}} for i in range(12)]
    return {"route_reflector_selector": OLD, "nodes": nodes}


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    """The upgrade's label rename; the selector is untouched."""
    v2 = copy.deepcopy(v1 or config_v1())
    for node in v2["nodes"]:
        if OLD in node["labels"]:
            node["labels"] = {NEW: ""}
    return v2


def traffic(n: int = 200, seed: int = 314) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    nodes = [f"wk-{i}" for i in range(12)]
    return [{"id": f"pod_{i:04d}", "src": rng.choice(nodes), "dst": rng.choice(nodes)} for i in range(n)]
