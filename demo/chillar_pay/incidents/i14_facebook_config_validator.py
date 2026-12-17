"""I14: a new persistent config value looks invalid to every client, which "fixes" it from the DB (SIMULATED).

Source postmortem: Facebook, 23 Sep 2010, "More details on today's outage"
(https://engineering.fb.com/2010/09/23/uncategorized/more-details-on-today-s-outage/).
An automated system checked cached configuration values and replaced invalid
ones from the persistent store. A change made the persistent value look
invalid, so every client queried the database cluster to fix it; errors from
the overwhelmed cluster were read as invalid values too, a feedback loop.

Kasauti sees the per-request part: every request now makes a database query it
did not make before (0 -> 1, a cost the handler reports). It does not reproduce
the feedback loop, which needs real load.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

PROFILE = "cache-config"


def _valid(value: Any) -> bool:
    return isinstance(value, int) and 0 < value <= 3600


def render(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    db_queries = 0
    value = cfg["feed_cache_ttl_s"]
    if not _valid(value):
        db_queries += 1                     # delete the cache key, re-read from the database
        value = 300                         # the validator's fallback
    return {"rendered": True, "ttl_s": value, "cost": {"db_queries": db_queries}}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": render(event, get_config(PROFILE))}


def config_v1() -> dict[str, Any]:
    return {"feed_cache_ttl_s": 300}


def config_v2(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    """The editor stores "5m"; the client-side validator only knows integers."""
    v2 = copy.deepcopy(v1 or config_v1())
    v2["feed_cache_ttl_s"] = "5m"
    return v2


def traffic(n: int = 200, seed: int = 923) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"feed_{i:04d}", "user": f"u{rng.randrange(10**6)}", "page": rng.choice(["home", "profile"])}
            for i in range(n)]
