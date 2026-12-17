"""Capture and compare in-process replay of synthetic requests."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping
from copy import deepcopy
from dataclasses import asdict, dataclass
from typing import Any

from kasauti.capture.pseudonymize import Pseudonymizer
from kasauti.capture.runtime import install_sdk_hooks, runtime_tape
from kasauti.capture.scanner import should_drop
from kasauti.capture.tape import TapeEntry, TapeRecorder, TapeReplay
from kasauti.verify.local_replay import Behaviour, Handler, run_one

install_sdk_hooks()  # boto3 clients made from here on read and write the active tape


@dataclass(frozen=True)
class SyntheticCapsule:
    request: dict[str, Any]
    stratum: str
    recorded: Behaviour
    tape: tuple[TapeEntry, ...] = ()

    def replay(self, handler: Handler, snapshot: dict[str, Any]) -> Behaviour:
        tape = TapeReplay(self.tape)
        with runtime_tape(tape):
            result = run_one(handler, deepcopy(self.request), snapshot)
        tape.assert_consumed()
        return result


@dataclass(frozen=True)
class SyntheticCapture:
    capsules: list[SyntheticCapsule]
    seen_by_stratum: dict[str, int]
    captured_by_stratum: dict[str, int]
    dropped_by_scanner: int = 0


def _tape_payload(entries: tuple[TapeEntry, ...]) -> list[dict[str, Any]]:
    return [asdict(entry) for entry in entries]


def capture_initialization(initializer: Callable[[], Handler]) -> tuple[Handler, tuple[TapeEntry, ...]]:
    """Collect a synthetic handler's initialization tape independently of requests."""
    tape = TapeRecorder()
    with runtime_tape(tape):
        handler = initializer()
    entries = tape.entries
    if should_drop(json.dumps(_tape_payload(entries), ensure_ascii=False), include_pii=False):
        raise ValueError("Initialization tape was rejected by the capture scanner")
    return handler, entries


def replay_initialization(initializer: Callable[[], Handler], entries: tuple[TapeEntry, ...]) -> Handler:
    tape = TapeReplay(entries)
    with runtime_tape(tape):
        handler = initializer()
    tape.assert_consumed()
    return handler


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
    dropped = 0
    pseudo = Pseudonymizer(key)
    for stratum, request in requests:
        seen[stratum] = seen.get(stratum, 0) + 1
        count = captured.setdefault(stratum, 0)
        if count >= limits.get(stratum, 0):
            continue
        sample, _report = pseudo.pseudonymize(request)
        # Write-time scanner after pseudonymization: shapes stay PII-like by design, so look for
        # secrets and canaries only; never store a flagged capsule.
        if should_drop(json.dumps(sample, ensure_ascii=False), include_pii=False):
            dropped += 1
            continue
        tape = TapeRecorder()
        with runtime_tape(tape):
            recorded = run_one(handler, deepcopy(sample), snapshot)
        entries = tape.entries
        payload = {"behaviour": recorded.to_json(), "tape": _tape_payload(entries)}
        if should_drop(json.dumps(payload, ensure_ascii=False), include_pii=False):
            dropped += 1
            continue
        capsule = SyntheticCapsule(sample, stratum, recorded, entries)
        capsules.append(capsule)
        captured[stratum] += 1
    return SyntheticCapture(capsules, seen, captured, dropped)
