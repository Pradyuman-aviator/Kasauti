"""Capture and compare in-process replay of synthetic requests."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from kasauti.capture.privacy import pseudonymize_payload
from kasauti.verify.local_replay import Behaviour, Handler, run_one


@dataclass(frozen=True)
class SyntheticCapsule:
    request: dict[str, Any]
    stratum: str
    recorded: Behaviour

    def replay(self, handler: Handler, snapshot: dict[str, Any]) -> Behaviour:
        return run_one(handler, deepcopy(self.request), snapshot)


@dataclass(frozen=True)
class SyntheticCapture:
    capsules: list[SyntheticCapsule]
    seen_by_stratum: dict[str, int]
    captured_by_stratum: dict[str, int]


def capture_synthetic(
    handler: Handler,
    requests: Iterable[tuple[str, dict[str, Any]]],
    snapshot: dict[str, Any],
    *,
    limits: Mapping[str, int],
    key: bytes,
) -> SyntheticCapture:
    """Capture up to the supplied quota per stratum using synthetic input."""
    if any(limit < 0 for limit in limits.values()):
        raise ValueError("capture limits must be nonnegative")
    seen: dict[str, int] = {}
    captured: dict[str, int] = {}
    capsules: list[SyntheticCapsule] = []
    for stratum, request in requests:
        seen[stratum] = seen.get(stratum, 0) + 1
        count = captured.setdefault(stratum, 0)
        if count >= limits.get(stratum, 0):
            continue
        sample = pseudonymize_payload(request, key=key)
        capsule = SyntheticCapsule(sample, stratum, run_one(handler, deepcopy(sample), snapshot))
        capsules.append(capsule)
        captured[stratum] += 1
    return SyntheticCapture(capsules, seen, captured)
