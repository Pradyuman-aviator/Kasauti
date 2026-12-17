"""S2: one template reads past the end of the input array (SIMULATED).

Source postmortem: CrowdStrike, 19 Jul 2024, "External Technical Root Cause
Analysis - Channel File 291". The IPC template type defined 21 input fields but
the sensor supplied 20; earlier template instances used a wildcard for the 21st
field, so it was never read. A new instance put a real criterion there, and the
content interpreter read out of bounds.

Here a channel-file update adds 12 template instances; one of them matches on
input index 20 for named-pipe events, and the interpreter raises IndexError.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

INPUT_FIELDS = 20
EVENT_TYPES = ["named_pipe", "process", "file"]


def evaluate(event: dict[str, Any], content: dict[str, Any]) -> list[str]:
    hits = []
    values = event["inputs"]                      # always INPUT_FIELDS values
    for tid, template in sorted(content["templates"].items()):
        if template["event_type"] != event["type"]:
            continue
        # a wildcard is skipped without reading the input, as in the sensor
        if all(want == "*" or values[idx] == want for idx, want in template["criteria"]):
            hits.append(tid)
    return hits


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": {"detections": evaluate(event, get_config("channel-file"))}}


def _template(event_type: str, k: int, extra: list[list[Any]] | None = None) -> dict[str, Any]:
    criteria = [[0, f"{event_type}_sig_{k}"], [3, "*"], [INPUT_FIELDS - 1, "*"]] + (extra or [])
    return {"event_type": event_type, "criteria": criteria}


def channel_file_v1() -> dict[str, Any]:
    templates = {f"T{k:04d}": _template(EVENT_TYPES[k % 3], k) for k in range(8)}
    templates["T0001"]["criteria"][0] = [0, "known_bad_pipe"]   # detects something in traffic
    return {"templates": templates}


BAD_TEMPLATE = "T0307"


def channel_file_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    """12 new template instances; T0307 puts a real criterion on the 21st field (index 20)."""
    v2 = copy.deepcopy(v1 or channel_file_v1())
    for k in range(300, 312):
        extra = [[20, r"\\.\pipe\evil"]] if f"T{k:04d}" == BAD_TEMPLATE else []
        t = _template(EVENT_TYPES[k % 3], k, extra)
        if extra:
            t["event_type"] = "named_pipe"
            t["criteria"][0] = [0, "*"]
        v2["templates"][f"T{k:04d}"] = t
    return v2


def traffic(n: int = 240, seed: int = 291) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    out = []
    for i in range(n):
        inputs = [f"v{rng.randint(0, 50)}" for _ in range(INPUT_FIELDS)]
        if rng.random() < 0.1:
            inputs[0] = "known_bad_pipe"
        out.append({"id": f"evt_{i:04d}", "type": EVENT_TYPES[i % 3], "inputs": inputs})
    return out
