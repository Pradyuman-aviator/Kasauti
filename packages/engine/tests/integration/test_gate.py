"""N12 (attestation attacks), N15 (unauthorized strategy), N26 (ambiguous responses), locally."""

import hashlib

import pytest

from demo.gate_world import APP, PROFILE, STRATEGIES, build_world, run_gate_demo
from kasauti.broker.broker import BrokerRefusal
from kasauti.enforce.extension import KasautiRefusal


def deployments(w):
    return w.appconfig.list_deployments(APP, "prod")


def test_gate_demo_only_the_attested_repair_gets_through(capsys):
    out = run_gate_demo()
    allowed = [k for k, v in out.items() if v.startswith("ALLOWED")]
    assert allowed == ["v43 repaired, attested, deployed through the broker"]
    assert len(out) == 8


def test_happy_path_consumes_intent_once():
    w = build_world()
    a = w.deploy(w.v43, 43)
    assert a.state == "SUBMITTED" and len(deployments(w)) == 1
    assert all(i["consumed"] for i in w.deps.intents.values())
    with pytest.raises(KasautiRefusal, match="no broker intent"):      # an intent can't be reused
        w.direct(43)


def test_n15_strategy_edited_after_attestation_refused():
    w = build_world()
    STRATEGIES_EDITED = dict(STRATEGIES["lin20-5m"], FinalBakeTimeInMinutes=0)
    w.appconfig.strategies = dict(STRATEGIES, **{"lin20-5m": STRATEGIES_EDITED})
    with pytest.raises(BrokerRefusal, match="edited after verification"):
        w.deploy(w.v43, 43)


def test_n15_bypassing_broker_with_forged_allatonce_intent_refused_by_stage2():
    w = build_world()
    w.deps.intents["forged"] = {"intent_id": "forged", "app": APP, "env": "prod", "profile": PROFILE,
                                "version": 43, "sha256": hashlib.sha256(w.v43).hexdigest(),
                                "strategy_id": "AllAtOnce", "consumed": False}
    with pytest.raises(KasautiRefusal, match="strategy AllAtOnce not attested"):
        w.direct(43, strategy="AllAtOnce")


def test_n26_timeout_after_accept_is_reconciled_not_redeployed():
    w = build_world()
    w.appconfig.faults = ["timeout_after"]
    a = w.deploy(w.v43, 43)
    states = [h[1] for h in a.history]
    assert "AMBIGUOUS" in states and a.state == "SUBMITTED" and a.deployment_number == 1
    assert len(deployments(w)) == 1                                   # duplicate deployments = 0


def test_n26_timeout_before_reaching_appconfig_retries_once():
    w = build_world()
    w.appconfig.faults = ["timeout_before"]
    a = w.deploy(w.v43, 43)
    states = [h[1] for h in a.history]
    assert "NOT_SUBMITTED" in states and a.state == "SUBMITTED"
    assert len(deployments(w)) == 1 and w.appconfig.calls == 2


def test_n26_another_deployment_lands_during_ambiguity_superseded():
    w = build_world()

    def other_lands_then_timeout(**kw):
        w.appconfig.deployments.setdefault((APP, "prod"), []).append(
            {"DeploymentNumber": 1, "Description": "someone else", "State": "COMPLETE"})
        raise TimeoutError("read timed out")

    w.appconfig.start_deployment = other_lands_then_timeout
    a = w.deploy(w.v43, 43)
    assert a.state == "SUPERSEDED" and len(deployments(w)) == 1
