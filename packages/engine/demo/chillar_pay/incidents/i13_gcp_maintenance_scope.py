"""I13: a maintenance config meant for a few servers in one zone hits several regions (SIMULATED).

Source postmortem: Google Cloud, 2 Jun 2019, incident cloud-networking/19009
(https://status.cloud.google.com/incident/cloud-networking/19009). A
configuration change intended for a small number of servers in a single region
was applied to a larger set across neighbouring regions; all instances of the
network control plane were descheduled in several locations, and network
capacity fell by more than half.

Here the maintenance selector loses its zone and job-pool filters, so it
deschedules control-plane jobs as well.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "maintenance-scope"
REGIONS = {"us-east1": ["b", "c", "d"], "us-east4": ["a", "b", "c"], "us-central1": ["a", "b", "c", "f"]}


def _jobs() -> list[dict[str, str]]:
    return [{"region": r, "zone": z, "pool": p} for r, zones in REGIONS.items() for z in zones
            for p in ("maint-pool", "network-control-plane")]


def _selected(job: dict[str, str], sel: dict[str, Any]) -> bool:
    return all(job[k] == v or (k == "region" and job[k].startswith(v.rstrip("*")) and v.endswith("*"))
               for k, v in sel.items())


def route(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    running = [j for j in _jobs() if not _selected(j, cfg["deschedule"])]
    cp = sum(1 for j in running if j["pool"] == "network-control-plane" and j["region"] == event["region"])
    return {"routed": cp >= 1, "control_plane_jobs": cp}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": route(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    return {"deschedule": {"region": "us-east1", "zone": "b", "pool": "maint-pool"}}


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    v2 = copy.deepcopy(v1 or config_v1())
    v2["deschedule"] = {"region": "us-*"}
    return v2


def traffic(n: int = 200, seed: int = 602) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"flow_{i:04d}", "region": rng.choice(list(REGIONS)), "dst": rng.choice(["yt", "gmail", "gce"])}
            for i in range(n)]
