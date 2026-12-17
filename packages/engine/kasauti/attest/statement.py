"""in-toto Statement v1 with Kasauti's config-verification predicate (§9.2, §10.5)."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Any

PREDICATE_TYPE = "https://github.com/Pradyuman-aviator/Kasauti/spec/predicate/config-verification/v0.1"
STATEMENT_TYPE = "https://in-toto.io/Statement/v1"


def sha256_hex(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_statement(
    *, app: str, profile: str, version: Any, content: bytes, environment: dict[str, str],
    purpose: str, baseline: dict[str, Any], policy: dict[str, str], verdict: str,
    deployment: dict[str, str], code: list[dict[str, Any]] | None = None,
    result: dict[str, Any] | None = None, approvals: list[dict[str, Any]] | None = None,
    requester: str | None = None, evidence: dict[str, str] | None = None,
    verifier: dict[str, str] | None = None, ttl: timedelta = timedelta(hours=24),
    now: datetime | None = None, extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    predicate: dict[str, Any] = {
        "purpose": purpose,
        "environment": environment,
        "baseline": baseline,
        "policy": policy,
        "code": code or [],
        "deployment": deployment,
        "verificationResult": verdict,
        "result": result or {},
        "approvals": approvals or [],
        "requester": requester,
        "evidence": evidence or {},
        "timeVerified": _iso(now),
        "expiresAt": _iso(now + ttl),
        "verifier": verifier or {},
    }
    predicate.update(extra or {})
    return {
        "_type": STATEMENT_TYPE,
        "subject": [{"name": f"appconfig://{app}/{profile}/{version}", "digest": {"sha256": sha256_hex(content)}}],
        "predicateType": PREDICATE_TYPE,
        "predicate": predicate,
    }
