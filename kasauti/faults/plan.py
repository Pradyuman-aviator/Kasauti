"""Deterministic fault plans (§7.13), declared in the contract with fixed seeds."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any


@dataclass
class FaultPlan:
    id: str
    dependency: str
    fault: str
    first_calls: int | None = None   # fault the first k attempts, then recover
    share: float | None = None       # or fault a deterministic share of attempts
    seed: int = 0
    response: Any = None

    def __post_init__(self) -> None:
        if self.fault not in {"timeout", "throttling", "partial_outage", "duplicate", "stale", "5xx"}:
            raise ValueError(f"Unknown fault plan type: {self.fault}")
        if self.first_calls is not None and (type(self.first_calls) is not int or self.first_calls < 0):
            raise ValueError("first_calls must be a nonnegative integer")
        if self.share is not None and not 0 <= self.share <= 1:
            raise ValueError("Fault share must be between zero and one")
        if self.first_calls is not None and self.share is not None:
            raise ValueError("Choose either first_calls or share")

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> FaultPlan:
        calls = d.get("calls")
        first = None
        if calls is not None:
            parts = calls.split() if isinstance(calls, str) else []
            if len(parts) != 2 or parts[0] != "first" or not parts[1].isdecimal():
                raise ValueError("Fault calls must use the form 'first N'")
            first = int(parts[1])
        return cls(d["id"], d["dependency"], d["fault"], first, d.get("share"), int(d.get("seed", 0)), d.get("response"))

    def fault_for(self, dependency: str, attempt: int, *, request_id: str = "") -> str | None:
        if dependency != self.dependency:
            return None
        if self.first_calls is not None:
            return self.fault if attempt <= self.first_calls else None
        if self.share is not None:
            return self.fault if random.Random(f"{self.seed}:{request_id}:{attempt}").random() < self.share else None
        return self.fault
