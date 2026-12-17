"""Deployment broker (§6.4, §8.2): the only principal allowed to start deployments.

It checks the attestation (same verifier as Stage 2), the strategy and its
parameter digest, and the environment's strategy policy; takes the
environment lock; writes a deployment intent and an action record; calls
`StartDeployment` with an action token in `Description`; and reconciles any
ambiguous response instead of retrying blind. `StartDeployment` has no
idempotency token, so the action token is how a deployment is matched to its
action afterwards.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from typing import Any

from kasauti.attest.dsse import canonical
from kasauti.attest.verifier import Expected, Refused, check_bindings, parse_envelope, verify_signature

DEFINITE_REFUSALS = ("KasautiRefusal", "ConflictException", "BadRequestException", "AccessDeniedException",
                     "ValidationException")


def strategy_digest(params: dict[str, Any]) -> str:
    keys = ("GrowthType", "GrowthFactor", "DeploymentDurationInMinutes", "FinalBakeTimeInMinutes")
    return hashlib.sha256(canonical({k: params.get(k) for k in keys})).hexdigest()


class BrokerRefusal(Exception):
    pass


@dataclass
class Action:
    action_id: str
    action_token: str
    state: str = "PLANNED"
    deployment_number: int | None = None
    history: list[tuple[str, str, str]] = field(default_factory=list)

    def move(self, to: str, why: str = "") -> None:
        self.history.append((self.state, to, why))
        self.state = to


@dataclass
class Broker:
    deps: Any                 # MemoryDeps-like: attestations, state, intents, env_policy, public_key
    appconfig: Any            # start_deployment, list_deployments, get_deployment, get_strategy
    reconcile_polls: int = 12  # every 10 s for 2 min in AWS; immediate here
    locks: dict[tuple[str, str], int] = field(default_factory=dict)
    fencing: int = 0
    actions: dict[str, Action] = field(default_factory=dict)

    # ---- locking -------------------------------------------------------------
    def _lock(self, app: str, env: str) -> int:
        if hasattr(self.deps, "acquire_lock"):
            token = self.deps.acquire_lock(app, env)
            if token is None:
                raise BrokerRefusal(f"Kasauti: environment {env} is locked by another action")
            return token
        if (app, env) in self.locks:
            raise BrokerRefusal(f"Kasauti: environment {env} is locked by another action")
        self.fencing += 1
        self.locks[(app, env)] = self.fencing
        return self.fencing

    def _unlock(self, app: str, env: str) -> None:
        if hasattr(self.deps, "release_lock"):
            self.deps.release_lock(app, env)
            return
        self.locks.pop((app, env), None)

    # ---- the deploy path -----------------------------------------------------
    def deploy(self, *, app: str, env: str, profile: str, version: Any, content: bytes,
               strategy_id: str, deployer: str) -> Action:
        """Fail closed: any dependency or data error is a BrokerRefusal, never a stray exception."""
        try:
            return self._deploy(app=app, env=env, profile=profile, version=version, content=content,
                                strategy_id=strategy_id, deployer=deployer)
        except BrokerRefusal:
            raise
        except Exception as exc:
            raise BrokerRefusal(f"Kasauti: broker error ({type(exc).__name__}: {exc}); failing closed. "
                                "If a submission was in flight, reconcile before retrying") from exc

    def _deploy(self, *, app: str, env: str, profile: str, version: Any, content: bytes,
                strategy_id: str, deployer: str) -> Action:
        sha = hashlib.sha256(content).hexdigest()
        found = self.deps.find_attestation(app, env, profile, sha)
        if not found:
            raise BrokerRefusal(f"Kasauti: no attestation for sha256:{sha[:8]}... Run: kasauti verify")
        att_id, env_json = found
        state = self.deps.current_state(app, env, profile)
        try:
            st = verify_signature(parse_envelope(env_json), self.deps.public_key)
            p = check_bindings(st, Expected(
                app=state.get("app_name", app), profile=state.get("profile_name", profile), version=version,
                content_sha256=sha, env_id=env, env_name=state.get("env_name", env),
                policy_digest=state["policy_digest"], baseline_version=state["baseline_version"],
                snapshot_digest=state.get("snapshot_digest"), revoked=set(state.get("revoked") or [])),
                attestation_id=att_id)
        except Refused as r:
            raise BrokerRefusal(r.reason) from None
        attested = p.get("deployment") or {}
        env_name = state.get("env_name", env)
        if strategy_id != attested.get("strategyId"):
            raise BrokerRefusal(f"Kasauti: strategy {strategy_id} not attested for {env_name} "
                                f"(attested: {attested.get('strategyId')})")
        if strategy_digest(self.appconfig.get_strategy(strategy_id)) != attested.get("strategyDigest"):
            raise BrokerRefusal(f"Kasauti: strategy {strategy_id} was edited after verification")
        if not self.deps.strategy_allowed(env_name, strategy_id, p.get("purpose", "deploy")):
            raise BrokerRefusal(f"Kasauti: strategy {strategy_id} not allowed in {env_name}")

        fence = self._lock(app, env)
        try:
            return self._submit(app, env, profile, version, sha, strategy_id, deployer, att_id, fence)
        finally:
            self._unlock(app, env)

    def _submit(self, app, env, profile, version, sha, strategy_id, deployer, att_id, fence) -> Action:
        a = Action(f"act_{uuid.uuid4().hex[:10]}", f"kat_{uuid.uuid4().hex[:12]}")
        self.actions[a.action_id] = a
        for s in ("LOCKED", "RECHECKED", "ATTESTED"):
            a.move(s)
        intent_id = f"int_{uuid.uuid4().hex[:10]}"
        intent = {"intent_id": intent_id, "app": app, "env": env, "profile": profile,
                  "version": version, "sha256": sha, "strategy_id": strategy_id,
                  "attestation": att_id, "deployer": deployer, "action_token": a.action_token, "consumed": False}
        if hasattr(self.deps, "put_intent"):
            self.deps.put_intent(intent)
        else:
            self.deps.intents[intent_id] = intent
        for attempt in range(2):                          # at most one retry, only from NOT_SUBMITTED
            latest = self.appconfig.latest_deployment_number(app, env)
            a.move("SUBMITTING", f"latest seen {latest}, fence {fence}")
            try:
                n = self.appconfig.start_deployment(
                    app=app, env=env, profile=profile, version=version, strategy=strategy_id,
                    description=f"kasauti action={a.action_token} intent={intent_id}",
                    latest_deployment_number=latest)
                a.deployment_number = n
                a.move("SUBMITTED", f"deployment {n}")
                return a
            except Exception as exc:  # classify
                name = type(exc).__name__
                if name in DEFINITE_REFUSALS:
                    a.move("REJECTED", f"{name}: {exc}")
                    return a
                a.move("AMBIGUOUS", f"{name}: {exc}")
                outcome = self._reconcile(a, app, env, latest)
                if outcome != "NOT_SUBMITTED" or attempt == 1:
                    return a
                a.move("RECHECKED", "retry after NOT_SUBMITTED")
        return a

    def _reconcile(self, a: Action, app: str, env: str, latest_seen: int) -> str:
        a.move("RECONCILING")
        for _ in range(self.reconcile_polls):
            newer = [d for d in self.appconfig.list_deployments(app, env) if d["DeploymentNumber"] > latest_seen]
            for d in newer:
                full = self.appconfig.get_deployment(app, env, d["DeploymentNumber"])
                if f"action={a.action_token}" in (full.get("Description") or ""):
                    a.deployment_number = d["DeploymentNumber"]
                    a.move("SUBMITTED", f"found by action token, deployment {a.deployment_number}")
                    return "SUBMITTED"
            if not newer:
                a.move("NOT_SUBMITTED", "no deployment carries the token; latest unchanged")
                return "NOT_SUBMITTED"
            a.move("SUPERSEDED", "another deployment landed; re-plan")
            return "SUPERSEDED"
        a.move("ESCALATED", "still unclear after reconciliation window")
        return "ESCALATED"
