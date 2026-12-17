"""Replay under every live code version (§7.4, §7.14).

During a deploy, or when one host never received the new build, more than one
code version reads the same configuration. A config change is safe only if it
is safe for each of them, so Stage 1 replays the corpus once per live code
version and keeps the worst verdict. Each reason is tagged with the code
version that produced it.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from kasauti.verify.engine import ORDER, Result, VerifyInput, verify
from kasauti.verify.local_replay import Handler


@dataclass
class VersionMatrixResult:
    verdict: str
    by_version: dict[str, Result]
    reasons: list[dict[str, Any]]
    record: dict[str, Any] = field(default_factory=dict)

    @property
    def blocking(self) -> bool:
        return self.verdict == "BLOCKED"

    @property
    def verdicts(self) -> dict[str, str]:
        return {code: res.verdict for code, res in self.by_version.items()}


def verify_code_versions(inp: VerifyInput, handlers: Mapping[str, Handler]) -> VersionMatrixResult:
    """Verify ``inp`` once per live code version; ``inp.handler`` is replaced by each handler."""
    if not handlers:
        raise ValueError("at least one live code version is required")
    by_version = {code: verify(dataclasses.replace(inp, handler=h)) for code, h in handlers.items()}
    verdict = max((r.verdict for r in by_version.values()), key=ORDER.__getitem__)
    reasons = [{**r, "code_version": code} for code, res in by_version.items() for r in res.reasons]
    verdicts = {code: res.verdict for code, res in by_version.items()}
    record = {
        "verdict": verdict,
        "code_versions": verdicts,
        "differs_by_code_version": len(set(verdicts.values())) > 1,
        "reasons": reasons,
        "per_version": {code: res.record for code, res in by_version.items()},
    }
    return VersionMatrixResult(verdict, by_version, reasons, record)
