"""Stage 2: the AppConfig PRE_START_DEPLOYMENT extension (§6.3).

Runs synchronously when `StartDeployment` is called. It never returns
`Content` (PRE_* extensions can rewrite content). A refusal is raised as an
error whose message carries Kasauti's reason, which AppConfig surfaces.

Checks, in order (first failure refuses):
 1  an attestation exists for (app, env, profile, SHA-256(Content))
 2  the signature is valid under the pinned public key
 3-9 bindings: subject, policy, baseline, inventory, freshness, verdict, purpose
 10 an unconsumed broker intent for this deployment exists; consumed atomically
 11 the intent's strategy equals the attested strategy and is allowed in this env

The AWS wiring (DynamoDB, ListDeployments) lives in `aws_deps.py`; the logic
here takes plain interfaces so it can be tested without AWS.
"""

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from typing import Any, Protocol

from kasauti.attest.verifier import Expected, Refused, check_bindings, parse_envelope, verify_signature


class EnforceDeps(Protocol):
    public_key: Any

    def find_attestation(self, app: str, env: str, profile: str, sha256: str) -> tuple[str, dict[str, Any]] | None: ...
    def current_state(self, app: str, env: str, profile: str) -> dict[str, Any]: ...
    def consume_intent(self, app: str, env: str, profile: str, version: Any, sha256: str,
                       action_token: str | None = None) -> dict[str, Any] | None: ...
    def strategy_allowed(self, env_name: str, strategy_id: str, purpose: str) -> bool: ...
    def strategy_params(self, strategy_id: str) -> dict[str, Any] | None: ...


class KasautiRefusal(Exception):
    """Raised to make AppConfig refuse the deployment."""


@dataclass
class Allowed:
    attestation_id: str
    intent_id: str
    strategy_id: str


def parse_event(event: dict[str, Any]) -> dict[str, Any]:
    content = base64.b64decode(event.get("Content") or "")
    return {
        "app": event["Application"]["Id"],
        "env": event["Environment"]["Id"],
        "profile": event["ConfigurationProfile"]["Id"],
        "version": event.get("ConfigurationVersion") or event.get("ContentVersion"),
        "sha256": hashlib.sha256(content).hexdigest(),
        "deployment_number": event.get("DeploymentNumber"),
        "action_token": next((w[len("action="):] for w in str(event.get("Description") or "").split()
                              if w.startswith("action=")), None),
    }


def enforce(event: dict[str, Any], deps: EnforceDeps) -> Allowed:
    """Fail closed: any error (DynamoDB, KMS, malformed data) refuses with KasautiRefusal."""
    try:
        return _enforce(event, deps)
    except KasautiRefusal:
        raise
    except Exception as exc:
        raise KasautiRefusal(f"Kasauti: BLOCKED. Gate error ({type(exc).__name__}: {exc}); failing closed") from exc


def _enforce(event: dict[str, Any], deps: EnforceDeps) -> Allowed:
    e = parse_event(event)
    found = deps.find_attestation(e["app"], e["env"], e["profile"], e["sha256"])
    if not found:
        raise KasautiRefusal(f"Kasauti: BLOCKED. No attestation for sha256:{e['sha256'][:8]}... "
                             f"({e['profile']} v{e['version']}) in env {e['env']}. Run: kasauti verify")
    att_id, envelope_json = found
    state = deps.current_state(e["app"], e["env"], e["profile"])
    try:
        st = verify_signature(parse_envelope(envelope_json), deps.public_key)
        p = check_bindings(st, Expected(
            app=state.get("app_name", e["app"]), profile=state.get("profile_name", e["profile"]),
            version=e["version"], content_sha256=e["sha256"], env_id=e["env"],
            env_name=state.get("env_name", e["env"]), policy_digest=state["policy_digest"],
            baseline_version=state["baseline_version"], snapshot_digest=state.get("snapshot_digest"),
            inventory_epoch=state.get("inventory_epoch"), revoked=set(state.get("revoked") or [])),
            attestation_id=att_id)
    except Refused as r:
        raise KasautiRefusal(r.reason) from None

    token = e["action_token"]
    intent = (deps.consume_intent(e["app"], e["env"], e["profile"], e["version"], e["sha256"], action_token=token)
              if token else deps.consume_intent(e["app"], e["env"], e["profile"], e["version"], e["sha256"]))
    if not intent:
        raise KasautiRefusal("Kasauti: no broker intent. Deploy with: kasauti deploy")
    attested = (p.get("deployment") or {}).get("strategyId")
    if intent.get("strategy_id") != attested:
        raise KasautiRefusal(f"Kasauti: strategy {intent.get('strategy_id')} not attested for "
                             f"{state.get('env_name', e['env'])} (attested: {attested})")
    # Re-check the strategy definition here too: the broker does, but Stage 2 must not trust the intent for it.
    from kasauti.broker.broker import strategy_digest

    params = deps.strategy_params(attested)
    if params is None or strategy_digest(params) != (p.get("deployment") or {}).get("strategyDigest"):
        raise KasautiRefusal(f"Kasauti: strategy {attested} differs from the one verified (edited after "
                             "verification, or its definition is unavailable)")
    if not deps.strategy_allowed(state.get("env_name", e["env"]), attested, p.get("purpose", "deploy")):
        raise KasautiRefusal(f"Kasauti: strategy {attested} not allowed in {state.get('env_name', e['env'])}")
    # Bind the intent to this very deployment: the broker puts its action token in Description, so a
    # direct StartDeployment can't spend an intent the broker wrote for its own (pending) submission.
    if "Description" in event:
        if not intent.get("action_token") or intent.get("action_token") != token:
            raise KasautiRefusal("Kasauti: deployment does not carry the broker's action token. Deploy with: kasauti deploy")
    return Allowed(att_id, intent.get("intent_id", ""), attested)


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:  # pragma: no cover - AWS
    from kasauti.enforce.aws_deps import AwsEnforceDeps

    allowed = enforce(event, AwsEnforceDeps.from_env())
    print(json.dumps({"kasauti": "allowed", **allowed.__dict__}))
    return {}  # never return Content
