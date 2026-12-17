"""I07: adding front-end capacity pushes every server past an OS thread limit (SIMULATED).

Source postmortem: AWS, 25 Nov 2020, "Summary of the Amazon Kinesis Event in the
Northern Virginia (US-EAST-1) Region" (https://aws.amazon.com/message/11201/).
Each front-end server keeps a thread per other server in the fleet. A small
capacity addition made every server exceed the maximum number of threads allowed
by an operating system configuration, and the front-end fleet failed.

Assumption, stated: the toy counts threads explicitly and enforces the host
limit in code. A real replay sandbox catches this only if it runs the fleet
membership through the same thread fan-out under the same OS limit.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "frontend-fleet"
OS_THREAD_LIMIT = 4096          # per host; an OS setting, not part of the config
THREADS_PER_PEER = 8
BASE_THREADS = 120


class ThreadLimitExceeded(RuntimeError):
    pass


def build_shard_map(cfg: dict[str, Any]) -> int:
    threads = BASE_THREADS + THREADS_PER_PEER * (len(cfg["members"]) - 1)
    if threads > OS_THREAD_LIMIT:
        raise ThreadLimitExceeded(f"{threads} threads > {OS_THREAD_LIMIT}")
    return threads


def put_record(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    build_shard_map(cfg)
    return {"accepted": True, "shard": event["partition_key"] % 64}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": put_record(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    return {"members": [f"fe-{i:03d}" for i in range(480)]}          # 120 + 8*479 = 3952 threads


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    """A relatively small capacity addition: 40 more hosts (about 8%)."""
    v2 = copy.deepcopy(v1 or config_v1())
    v2["members"] += [f"fe-{i:03d}" for i in range(480, 520)]        # 120 + 8*519 = 4272 threads
    return v2


def traffic(n: int = 200, seed: int = 1125) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"kin_{i:04d}", "stream": rng.choice(["cognito-events", "cw-metrics", "orders"]),
             "partition_key": rng.randrange(10**6)} for i in range(n)]
