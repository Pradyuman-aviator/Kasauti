"""The gate, end to end without AWS: attest -> broker -> AppConfig -> Stage 2 (SIMULATED).

Used by tests (N12, N15, N26) and `python -m kasauti.cli demo GATE`.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass
from typing import Any

from demo.chillar_pay import data
from kasauti.attest.signer import LocalSigner, sign_statement
from kasauti.attest.statement import build_statement
from kasauti.attest.verifier import load_public_key
from kasauti.broker.broker import Broker, BrokerRefusal, strategy_digest
from kasauti.broker.fake_appconfig import FakeAppConfig
from kasauti.diff.units import apply_units, diff
from kasauti.enforce.extension import KasautiRefusal, enforce
from kasauti.enforce.memory_deps import MemoryDeps

APP, PROFILE = "chillar-pay", "risk-features"
STRATEGIES = {
    "lin20-5m": {"GrowthType": "LINEAR", "GrowthFactor": 20, "DeploymentDurationInMinutes": 5, "FinalBakeTimeInMinutes": 5},
    "AllAtOnce": {"GrowthType": "LINEAR", "GrowthFactor": 100, "DeploymentDurationInMinutes": 0, "FinalBakeTimeInMinutes": 10},
}


def as_bytes(cfg: dict[str, Any]) -> bytes:
    return json.dumps(cfg, sort_keys=True).encode()


def repaired_v43() -> dict[str, Any]:
    """v43 with both device-rule edits reverted: the repair that passes without a human (152 of 154 edits).

    Reverting only the fallback keeps the undeclared velocity edit, which IA-12 does not cover, so that
    option needs a human."""
    v42 = data.risk_features_v42()
    device = {"device_rules.new_device.fallback", "device_rules.new_device.velocity_limit_per_hour"}
    units = [u for u in diff(v42, data.risk_features_v43(v42)) if u.id not in device]
    return apply_units(v42, units)


@dataclass
class World:
    signer: LocalSigner
    deps: MemoryDeps
    appconfig: FakeAppConfig
    broker: Broker
    v43: bytes
    att_id: str

    def attest(self, content: bytes, version: Any, env: str = "prod", env_name: str = "prod",
               strategy: str = "lin20-5m", policy_digest: str = "pd1", purpose: str = "repair") -> str:
        st = build_statement(
            app=APP, profile=PROFILE, version=version, content=content,
            environment={"id": env, "name": env_name}, purpose=purpose,
            baseline={"version": 42}, policy={"id": "pol_88", "digest": policy_digest}, verdict="PASS",
            deployment={"strategyId": strategy, "strategyDigest": strategy_digest(STRATEGIES[strategy])})
        att_id = f"att_{hashlib.sha256(content).hexdigest()[:8]}_{env}"
        self.deps.attestations[(APP, env, PROFILE, hashlib.sha256(content).hexdigest())] = (
            att_id, sign_statement(st, self.signer).to_json())
        return att_id

    def deploy(self, content: bytes, version: Any, strategy: str = "lin20-5m", env: str = "prod"):
        return self.broker.deploy(app=APP, env=env, profile=PROFILE, version=version, content=content,
                                  strategy_id=strategy, deployer="role/risk-owner")

    def direct(self, version: Any, env: str = "prod", strategy: str = "lin20-5m"):
        """A direct StartDeployment by some other role (IAM denies this in AWS)."""
        return self.appconfig.direct_start(app=APP, env=env, profile=PROFILE, version=version, strategy=strategy,
                                           description="manual", latest_deployment_number=None)


def build_world() -> World:
    signer = LocalSigner()
    deps = MemoryDeps(public_key=load_public_key(signer.public_key_der()), strategies=STRATEGIES)
    for env in ("prod", "staging"):
        deps.state[(APP, env, PROFILE)] = {"env_name": env, "policy_digest": "pd1", "baseline_version": 42}
    v43 = as_bytes(repaired_v43())
    tampered = copy.deepcopy(repaired_v43())
    tampered["categories"]["5411"]["decline_threshold"] = 0.99          # one field changed after signing
    contents = {(APP, PROFILE, 43): v43, (APP, PROFILE, 44): as_bytes(tampered)}
    appconfig = FakeAppConfig(contents, STRATEGIES)
    appconfig.extension = lambda ev: enforce(ev, deps)
    broker = Broker(deps, appconfig)
    w = World(signer, deps, appconfig, broker, v43, "")
    w.att_id = w.attest(v43, 43)
    return w


def run_gate_demo() -> dict[str, Any]:
    out: dict[str, Any] = {}

    def attempt(label: str, fn) -> None:
        try:
            r = fn()
            msg = f"ALLOWED ({getattr(r, 'state', r)})"
        except (BrokerRefusal, KasautiRefusal) as exc:
            msg = f"REFUSED: {exc}"
        out[label] = msg
        print(f"  {label:<58} {msg}")

    print("\n== Gate demo: attestation, broker and Stage 2 (no AWS; SIMULATED)")
    w = build_world()
    attempt("v43 repaired, attested, deployed through the broker", lambda: w.deploy(w.v43, 43))
    w2 = build_world()
    v44 = w2.appconfig.contents[(APP, PROFILE, 44)]
    attempt("v44: one field changed after signing (broker)", lambda: w2.deploy(v44, 44))
    attempt("v44: direct StartDeployment, bypassing the broker", lambda: w2.direct(44))
    w2.deps.attestations[(APP, "prod", PROFILE, hashlib.sha256(v44).hexdigest())] = \
        w2.deps.attestations[(APP, "prod", PROFILE, hashlib.sha256(w2.v43).hexdigest())]
    attempt("v44: index entry forged to point at v43's attestation", lambda: w2.deploy(v44, 44))
    w3 = build_world()
    w3.deps.attestations.clear()
    w3.attest(w3.v43, 43, env="staging", env_name="staging")
    w3.deps.attestations[(APP, "prod", PROFILE, hashlib.sha256(w3.v43).hexdigest())] = \
        w3.deps.attestations[(APP, "staging", PROFILE, hashlib.sha256(w3.v43).hexdigest())]
    attempt("v43 with its staging attestation, for prod", lambda: w3.deploy(w3.v43, 43))
    w4 = build_world()
    w4.deps.state[(APP, "prod", PROFILE)]["policy_digest"] = "pd2"
    attempt("v43 after a rule was added (policy changed)", lambda: w4.deploy(w4.v43, 43))
    w5 = build_world()
    attempt("v43 with AllAtOnce instead of the attested strategy", lambda: w5.deploy(w5.v43, 43, "AllAtOnce"))
    attempt("v43 direct StartDeployment with no broker intent", lambda: w5.direct(43))
    return out
