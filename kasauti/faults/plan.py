"""Deterministic fault plans (§7.13), declared in the contract with fixed seeds."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any


@dataclass
class FaultPlan:
    id: str
    dependency: str
    fault: str                    # timeout | throttling
    first_calls: int | None = None   # fault the first k attempts, then recover
    share: float | None = None       # or fault a deterministic share of attempts
    seed: int = 0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> FaultPlan:
        calls = d.get("calls")
        first = int(calls.split()[1]) if isinstance(calls, str) and calls.startswith("first") else None
        return cls(d["id"], d["dependency"], d["fault"], first, d.get("share"), int(d.get("seed", 0)))

    def fault_for(self, dependency: str, attempt: int) -> str | None:
        if dependency != self.dependency:
            return None
        if self.first_calls is not None:
            return self.fault if attempt <= self.first_calls else None
        if self.share is not None:
            return self.fault if random.Random(f"{self.seed}:{attempt}").random() < self.share else None
        return self.fault
