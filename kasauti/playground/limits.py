"""Playground limits (§13.1): per-session token bucket, global daily cap, kill switch.

- Token bucket: 5 verifications per session, refilled evenly over 10 minutes.
- Daily cap: every verification in the playground counts against one global
  counter per UTC day (`KASAUTI_PLAYGROUND_DAILY_CAP`, default 500).
- Kill switch: `KASAUTI_PLAYGROUND_DISABLED=1` turns every action into a 503.

Two stores share one interface: `MemoryStore` (tests, the local dev server)
and `DynamoStore` (Lambda; item `PLAY#<session>` / `BUCKET`, and
`PLAY#DAILY` / `<yyyy-mm-dd>`, both written with conditional updates so two
concurrent Lambdas cannot both spend the last token). boto3 is imported lazily.
"""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol

BUCKET_CAPACITY = 5
BUCKET_WINDOW_S = 600.0
DEFAULT_DAILY_CAP = 500


class LimitExceeded(Exception):
    """Raised with an HTTP status (429 or 503) and a message a judge can read."""

    def __init__(self, status: int, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.status, self.message, self.retry_after = status, message, retry_after


def disabled() -> bool:
    return os.environ.get("KASAUTI_PLAYGROUND_DISABLED", "").strip().lower() in ("1", "true", "yes", "on")


def daily_cap() -> int:
    try:
        return max(0, int(os.environ.get("KASAUTI_PLAYGROUND_DAILY_CAP", DEFAULT_DAILY_CAP)))
    except ValueError:
        return DEFAULT_DAILY_CAP


def utc_day(now: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(now))


class Store(Protocol):
    def take_token(self, session: str, now: float, capacity: int, window_s: float) -> tuple[bool, float]:
        """Spend one token. Returns (taken, seconds until the next token)."""
        ...

    def count_daily(self, day: str, cap: int) -> bool:
        """Add one to the day's counter if it is below `cap`. Returns whether it was added."""
        ...


def _refill(tokens: float, updated: float, now: float, capacity: int, window_s: float) -> float:
    return min(float(capacity), tokens + max(0.0, now - updated) * capacity / window_s)


@dataclass
class MemoryStore:
    buckets: dict[str, tuple[float, float]] = field(default_factory=dict)   # session -> (tokens, updated)
    daily: dict[str, int] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def take_token(self, session: str, now: float, capacity: int, window_s: float) -> tuple[bool, float]:
        with self.lock:
            tokens, updated = self.buckets.get(session, (float(capacity), now))
            tokens = _refill(tokens, updated, now, capacity, window_s)
            if tokens < 1.0:
                self.buckets[session] = (tokens, now)
                return False, (1.0 - tokens) * window_s / capacity
            self.buckets[session] = (tokens - 1.0, now)
            return True, 0.0

    def count_daily(self, day: str, cap: int) -> bool:
        with self.lock:
            if self.daily.get(day, 0) >= cap:
                return False
            self.daily[day] = self.daily.get(day, 0) + 1
            return True


class DynamoStore:
    """DynamoDB-backed store on the Kasauti table (pk/sk, ttl)."""

    def __init__(self, table: Any = None, table_name: str | None = None, retries: int = 3):
        if table is None:
            import boto3  # lazy: only needed in AWS

            table = boto3.resource("dynamodb").Table(table_name or os.environ["KASAUTI_TABLE"])
        self.table, self.retries = table, retries

    def take_token(self, session: str, now: float, capacity: int, window_s: float) -> tuple[bool, float]:
        from botocore.exceptions import ClientError  # lazy

        key = {"pk": f"PLAY#{session}", "sk": "BUCKET"}
        for _ in range(self.retries):
            item = self.table.get_item(Key=key, ConsistentRead=True).get("Item")
            if item:
                tokens = _refill(float(item["tokens"]), float(item["updated"]), now, capacity, window_s)
                cond, vals = "updated = :old", {":old": item["updated"]}
            else:
                tokens, cond, vals = float(capacity), "attribute_not_exists(pk)", {}
            if tokens < 1.0:
                return False, (1.0 - tokens) * window_s / capacity
            try:
                self.table.update_item(
                    Key=key, UpdateExpression="SET tokens = :t, updated = :u, #ttl = :ttl",
                    ConditionExpression=cond, ExpressionAttributeNames={"#ttl": "ttl"},
                    ExpressionAttributeValues={**vals, ":t": Decimal(str(round(tokens - 1.0, 6))),
                                               ":u": Decimal(str(round(now, 3))),
                                               ":ttl": int(now + 2 * window_s)})
                return True, 0.0
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                    raise
        return False, 1.0   # lost the race three times: treat as limited, the judge retries

    def count_daily(self, day: str, cap: int) -> bool:
        from botocore.exceptions import ClientError  # lazy

        try:
            self.table.update_item(
                Key={"pk": "PLAY#DAILY", "sk": day}, UpdateExpression="ADD #n :one SET #ttl = :ttl",
                ConditionExpression="attribute_not_exists(#n) OR #n < :cap",
                ExpressionAttributeNames={"#n": "count", "#ttl": "ttl"},
                ExpressionAttributeValues={":one": 1, ":cap": cap, ":ttl": int(time.time()) + 3 * 86400})
            return True
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return False
            raise


@dataclass
class Limits:
    store: Store = field(default_factory=MemoryStore)
    capacity: int = BUCKET_CAPACITY
    window_s: float = BUCKET_WINDOW_S
    clock: Any = time.time

    def check_enabled(self) -> None:
        if disabled():
            raise LimitExceeded(503, "The Kasauti playground is switched off right now (kill switch). "
                                     "The recorded demo and the repository still work.")

    def spend(self, session: str) -> None:
        """Charge one verification to `session` and to today's global budget."""
        self.check_enabled()
        now = self.clock()
        ok, wait = self.store.take_token(session, now, self.capacity, self.window_s)
        if not ok:
            raise LimitExceeded(429, f"Rate limit: {self.capacity} verifications per "
                                     f"{int(self.window_s // 60)} minutes per session. "
                                     f"Try again in {int(wait) + 1} s.", retry_after=int(wait) + 1)
        if not self.store.count_daily(utc_day(now), daily_cap()):
            raise LimitExceeded(503, "The playground's daily budget is used up. It resets at 00:00 UTC.")
