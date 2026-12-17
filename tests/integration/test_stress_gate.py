"""The adversarial gate suite (bench/stress_gate.py): every case must hit, plus focused regressions."""

import base64
import hashlib

import pytest

from bench.stress_gate import cases, run
from demo.gate_world import APP, PROFILE, build_world
from kasauti.attest.verifier import Refused, parse_envelope
from kasauti.broker.broker import BrokerRefusal
from kasauti.enforce.extension import KasautiRefusal, enforce

RESULTS = run()


def test_suite_is_large_distinct_and_balanced():
    cs = cases()
    assert len(cs) >= 40
    assert len({c["attack"] for c in cs}) == len(cs)
    assert len({c["id"] for c in cs}) == len(cs)
    fams = {c["family"] for c in cs}
    assert {"envelope", "statement", "broker", "index", "fail-closed", "positive"} <= fams
    assert sum(c["expected"] == "ALLOW" for c in cs) >= 3       # refusing everything must not score


@pytest.mark.parametrize("r", RESULTS, ids=[r["id"] for r in RESULTS])
def test_every_case_hits(r):
    assert r["got"] != "CRASH", r["detail"]
    assert r["hit"], f"{r['attack']}: expected {r['expected']}, got {r['got']} ({r['detail']})"


# ---- regressions for the bugs the suite found ----------------------------------------------------

def _event(w, version=43, description="manual"):
    return {"Application": {"Id": APP}, "Environment": {"Id": "prod"}, "ConfigurationProfile": {"Id": PROFILE},
            "ConfigurationVersion": version, "Content": base64.b64encode(w.v43).decode(),
            "Description": description}


def test_malformed_envelope_is_a_refusal_not_a_crash():
    for bad in (None, "{}", {"payloadType": "x"}, {"payloadType": "x", "payload": "%%%"},
                {"payload": "e30="}, {"payloadType": "x", "payload": "e30=", "signatures": "nope"}):
        with pytest.raises(Refused):
            parse_envelope(bad)


def test_stage2_dependency_error_fails_closed_with_refusal():
    w = build_world()

    def boom(*a, **k):
        raise RuntimeError("DynamoDB down")

    w.deps.find_attestation = boom
    with pytest.raises(KasautiRefusal, match="failing closed"):
        enforce(_event(w), w.deps)


def test_broker_dependency_error_fails_closed_with_refusal():
    w = build_world()

    def boom(*a, **k):
        raise RuntimeError("AppConfig down")

    w.appconfig.get_strategy = boom
    with pytest.raises(BrokerRefusal, match="failing closed"):
        w.deploy(w.v43, 43)
    assert not w.appconfig.deployments


def test_direct_deploy_cannot_spend_the_brokers_pending_intent():
    w = build_world()
    w.deps.intents["i"] = {"intent_id": "i", "app": APP, "env": "prod", "profile": PROFILE, "version": 43,
                           "sha256": hashlib.sha256(w.v43).hexdigest(), "strategy_id": "lin20-5m",
                           "action_token": "kat_real", "consumed": False}
    with pytest.raises(KasautiRefusal, match="action token"):
        enforce(_event(w, description="manual"), w.deps)
    w.deps.intents["i"]["consumed"] = False
    with pytest.raises(KasautiRefusal, match="no broker intent"):   # a guessed token matches nothing
        enforce(_event(w, description="kasauti action=kat_guess intent=i"), w.deps)
    assert enforce(_event(w, description="kasauti action=kat_real intent=i"), w.deps).intent_id == "i"


def test_stale_intent_does_not_block_the_next_broker_deploy():
    w = build_world()
    real = w.appconfig.latest_deployment_number

    def down(*a, **k):
        raise RuntimeError("AppConfig down")

    w.appconfig.latest_deployment_number = down                      # fails after the intent is written
    with pytest.raises(BrokerRefusal):
        w.deploy(w.v43, 43)
    w.appconfig.latest_deployment_number = real
    assert w.deploy(w.v43, 43).state == "SUBMITTED"


def test_revocation_follows_the_signed_run_not_the_index_id():
    from bench.stress_gate import index, signed, statement
    w = build_world()
    index(w, signed(w, statement(w, evidence={"run": "r1"})), att_id="att_renamed")
    w.deps.state[(APP, "prod", PROFILE)]["revoked"] = ["att_r1"]
    with pytest.raises(BrokerRefusal, match="revoked"):
        w.deploy(w.v43, 43)
