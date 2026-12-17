"""Signed scope grants: what the runtime scope guard is allowed to act on (§7.8, #23).

Stage 1 for a destructive job measures its effect against the inventory
(`kasauti.scope.effect.measure`). Only a PASS is signed. The statement is a
normal Kasauti statement with purpose "scope"; its predicate carries the
authorization, the exact target set and the plan version the job must run.

`load_grant` is what the guard runs before every destructive call: it verifies
the signature with the pinned key and refuses anything not signed, not a scope
PASS, tampered, expired or revoked.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from kasauti.attest.statement import build_statement
from kasauti.attest.verifier import Refused, parse_envelope, verify_signature
from kasauti.scope.effect import ScopeResult

APP = "chillar-pay"
PURPOSE = "scope"


def canonical(plan: dict[str, Any]) -> bytes:
    return json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()


def plan_version(plan: dict[str, Any]) -> str:
    """The version the guard binds to: the sha256 of the plan the job actually runs."""
    return hashlib.sha256(canonical(plan)).hexdigest()


def _targets_sha(targets: list[str]) -> str:
    return hashlib.sha256("\n".join(targets).encode()).hexdigest()


def _authz_digest(authz: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(authz, sort_keys=True).encode()).hexdigest()


def scope_statement(*, job: str, plan: dict[str, Any], result: ScopeResult, authorization: dict[str, Any],
                    author: str, run_id: str, ttl: timedelta = timedelta(hours=12),
                    now: datetime | None = None) -> dict[str, Any]:
    if result.verdict != "PASS":
        raise ValueError(f"only a PASS is signed, got {result.verdict}")
    authz = {k: authorization[k] for k in ("authz_id", "max_targets_abs", "authorized_by") if k in authorization}
    return build_statement(
        app=APP, profile=job, version=plan_version(plan), content=canonical(plan),
        environment={"id": "prod", "name": "prod"}, purpose=PURPOSE, baseline={},
        policy={"id": "scope-hard-limits", "digest": _authz_digest(authz)}, verdict=result.verdict,
        deployment={}, requester=author, evidence={"run": run_id}, ttl=ttl, now=now,
        extra={"scope": {"authorization": authz, "targetSet": result.target_set,
                         "targetSetSha256": result.target_set_sha256, "effect": result.effect,
                         "inventoryEpoch": result.inventory_digest, "message": result.message}})


@dataclass(frozen=True)
class Grant:
    run_id: str
    authorization: dict[str, Any]       # authz_id, max_targets_abs, expires_at (epoch), digest
    target_set: frozenset[str]
    plan_version: str


def load_grant(envelope: Any, public_key: Any, *, job: str, run_id: str, revoked: set[str]) -> Grant:
    st = verify_signature(parse_envelope(envelope), public_key)
    pred = st.get("predicate") or {}
    subject = (st.get("subject") or [{}])[0]
    prefix = f"appconfig://{APP}/{job}/"
    if pred.get("purpose") != PURPOSE or not str(subject.get("name", "")).startswith(prefix):
        raise Refused(3, f"Kasauti: not a scope grant for {job}")
    if pred.get("verificationResult") != "PASS":
        raise Refused(4, "Kasauti: scope was not verified PASS")
    if (pred.get("evidence") or {}).get("run") != run_id:
        raise Refused(3, "Kasauti: scope grant is for another run")
    if f"att_{run_id}" in revoked or run_id in revoked:
        raise Refused(7, "Kasauti: scope grant revoked")
    scope = pred.get("scope") or {}
    targets = scope.get("targetSet")
    if not isinstance(targets, list) or _targets_sha(targets) != scope.get("targetSetSha256"):
        raise Refused(2, "Kasauti: target set does not match its signed digest")
    authz = dict(scope.get("authorization") or {})
    authz["digest"] = pred["policy"]["digest"]
    authz["expires_at"] = datetime.fromisoformat(pred["expiresAt"].replace("Z", "+00:00")).timestamp()
    return Grant(run_id, authz, frozenset(targets), subject["name"][len(prefix):])
