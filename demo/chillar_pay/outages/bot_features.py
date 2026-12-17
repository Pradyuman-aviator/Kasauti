"""S1: a feature file doubles and the consumer panics (SIMULATED).

Source postmortem: Cloudflare, 18 Nov 2025, "Cloudflare outage on November 18, 2025"
(https://blog.cloudflare.com/18-november-2025-outage/). A permissions change made a
metadata query return columns from a second database too; the generated bot
feature file held every feature twice, went past the consumer's preallocated
limit of 200, and the consumer's `unwrap()` on that error panicked.

Here the generator's query loses its database filter, 107 features become 214
entries with duplicate names, and `bot_score` raises on load.
"""

from __future__ import annotations

import random
from typing import Any

from kasauti.configaccess import get_config

FEATURE_LIMIT = 200          # preallocated by the consumer
N_FEATURES = 107
N_SIGNALS = 8


class FeatureLimitExceeded(RuntimeError):
    """Stands in for Rust's panic on `.unwrap()` of the limit error."""


def metadata_rows() -> list[dict[str, Any]]:
    """Column metadata as the query sees it after the permissions change: two databases."""
    names = [f"f{i:03d}" for i in range(N_FEATURES)]
    return [{"database": db, "table": "http_requests_features", "name": n} for db in ("default", "r0") for n in names]


def generate_feature_file(rows: list[dict[str, Any]], *, filter_database: bool = True) -> dict[str, Any]:
    """The generator: one entry per column the query returns."""
    selected = [r for r in rows if r["table"] == "http_requests_features"
                and (not filter_database or r["database"] == "default")]
    return {"features": [{"name": r["name"], "signal": int(r["name"][1:]) % N_SIGNALS,
                          "weight": round(((int(r["name"][1:]) * 37) % 11) / 100, 2)} for r in selected]}


def feature_file_v1() -> dict[str, Any]:
    return generate_feature_file(metadata_rows())


def feature_file_v2_no_filter() -> dict[str, Any]:
    return generate_feature_file(metadata_rows(), filter_database=False)


def load_features(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    features = cfg["features"]
    if len(features) > FEATURE_LIMIT:
        raise FeatureLimitExceeded(f"{len(features)} features > limit {FEATURE_LIMIT}")
    return features


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    features = load_features(get_config("bot-features"))
    score = sum(f["weight"] * event["signals"][f["signal"]] for f in features)
    bot_score = max(1, 99 - int(score))
    return {"statusCode": 200, "body": {"bot_score": bot_score, "action": "challenge" if bot_score < 30 else "allow"}}


def traffic(n: int = 200, seed: int = 1118) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return [{"id": f"req_{i:04d}", "signals": [rng.randint(0, 9) for _ in range(N_SIGNALS)]} for i in range(n)]
