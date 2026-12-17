"""Properties of the Stage 2 deploy gate (kasauti/enforce/extension.py) on the in-memory world.

9. Fail closed and bind tightly:
   - any event (fuzzed fields, wrong types, junk) ends in Allowed or KasautiRefusal, never another
     exception; Allowed only for the attested content with the broker's intent, and only once;
   - one changed byte of the deployed content is refused;
   - a statement edited after signing is refused, whether it keeps the old signature or is
     re-signed by another key;
   - even a statement edited and re-signed with the real key (an insider, or a verifier bug) is only
     allowed when every binding still matches the deployment: content digest, name, environment,
     policy, baseline, a deploying verdict, a deploying purpose, and not expired.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
from datetime import datetime, timezone

import pytest
from hypothesis import event, example, given, settings
from hypothesis import strategies as st
from prop_support import examples, mutated

from demo.gate_world import APP, PROFILE, build_world
from kasauti.attest.signer import LocalSigner, sign_statement
from kasauti.enforce.extension import Allowed, KasautiRefusal, enforce

TOKEN = "kat_prop"


def _world():
    w = build_world()
    sha = hashlib.sha256(w.v43).hexdigest()
    w.deps.intents["i"] = {"intent_id": "i", "app": APP, "env": "prod", "profile": PROFILE, "version": 43,
                           "sha256": sha, "strategy_id": "lin20-5m", "action_token": TOKEN, "consumed": False}
    return w, sha


def _event(w) -> dict:
    return {"Application": {"Id": APP}, "Environment": {"Id": "prod"}, "ConfigurationProfile": {"Id": PROFILE},
            "ConfigurationVersion": 43, "Content": base64.b64encode(w.v43).decode(),
            "Description": f"kasauti action={TOKEN} intent=i", "DeploymentNumber": 1}


W0, _ = _world()
VALID = _event(W0)
STATEMENT = json.loads(base64.b64decode(next(iter(W0.deps.attestations.values()))[1]["payload"]))


def event_outcome(out) -> None:
    event("allowed" if isinstance(out, Allowed) else "refused")


def _gate(event, deps):
    try:
        return enforce(event, deps)
    except KasautiRefusal as r:
        return r


def test_the_valid_deployment_is_allowed_exactly_once():
    w, _ = _world()
    assert isinstance(_gate(_event(w), w.deps), Allowed)
    assert isinstance(_gate(_event(w), w.deps), KasautiRefusal)


@settings(max_examples=examples(200))
@given(mutated(VALID))
@example({})
@example(None)
@example({**VALID, "Content": None})
@example({**VALID, "Content": "%%%not base64"})
@example({**VALID, "Description": None})
@example({**VALID, "ConfigurationVersion": "43"})
@example({**VALID, "Application": "chillar-pay"})
def test_any_event_is_allowed_only_for_the_attested_deployment(event):
    w, sha = _world()
    out = _gate(event, w.deps)
    assert isinstance(out, (Allowed, KasautiRefusal))
    event_outcome(out)
    if isinstance(out, Allowed):
        assert hashlib.sha256(base64.b64decode(event["Content"])).hexdigest() == sha
        assert (event["Application"]["Id"], event["Environment"]["Id"], event["ConfigurationProfile"]["Id"]) == \
            (APP, "prod", PROFILE)
        assert str(event.get("ConfigurationVersion") or event.get("ContentVersion")) == "43"
        assert w.deps.intents["i"]["consumed"]
        assert isinstance(_gate(event, w.deps), KasautiRefusal)      # an intent is spent once


@settings(max_examples=examples(100))
@given(st.data())
def test_one_changed_content_byte_is_refused(data):
    w, _ = _world()
    raw = bytearray(w.v43)
    i = data.draw(st.integers(0, len(raw) - 1))
    raw[i] ^= data.draw(st.integers(1, 255))
    out = _gate({**_event(w), "Content": base64.b64encode(bytes(raw)).decode()}, w.deps)
    assert isinstance(out, KasautiRefusal) and "No attestation" in str(out)
    assert not w.deps.intents["i"]["consumed"]


def _install(w, sha, statement, signer=None, keep_signature=False):
    key = (APP, "prod", PROFILE, sha)
    att_id, env = w.deps.attestations[key]
    if keep_signature:
        payload = json.dumps(statement, sort_keys=True, separators=(",", ":")).encode()
        env = {**env, "payload": base64.b64encode(payload).decode()}
    else:
        env = sign_statement(statement, signer).to_json()
    w.deps.attestations[key] = (att_id, env)


@settings(max_examples=examples(100))
@given(mutated(STATEMENT), st.booleans())
def test_a_statement_edited_after_signing_is_refused(statement, keep_signature):
    if statement == STATEMENT:
        return
    w, sha = _world()
    _install(w, sha, statement, signer=LocalSigner(), keep_signature=keep_signature)
    out = _gate(_event(w), w.deps)
    assert isinstance(out, KasautiRefusal)
    assert not w.deps.intents["i"]["consumed"]


@settings(max_examples=examples(200))
@given(mutated(STATEMENT))
@example({**STATEMENT, "predicate": {**STATEMENT["predicate"], "verificationResult": "BLOCKED"}})
@example({**STATEMENT, "predicate": {**STATEMENT["predicate"], "purpose": "audit"}})
@example({**STATEMENT, "predicate": {**STATEMENT["predicate"], "expiresAt": "2000-01-01T00:00:00Z"}})
@example({**STATEMENT, "predicate": {**STATEMENT["predicate"], "verificationResult": "REVIEW_REQUIRED"}})
@example({**STATEMENT, "predicate": {**STATEMENT["predicate"], "verificationResult": "REVIEW_REQUIRED",
                                     "approvals": [{"approver": None}], "requester": None}})
@example({**STATEMENT, "subject": [STATEMENT["subject"][0], {"name": "x", "digest": {}}]})
def test_a_validly_signed_statement_is_allowed_only_if_every_binding_matches(statement):
    w, sha = _world()
    _install(w, sha, copy.deepcopy(statement), signer=w.signer)
    out = _gate(_event(w), w.deps)
    assert isinstance(out, (Allowed, KasautiRefusal))
    event_outcome(out)
    if isinstance(out, Allowed):
        subj, p = statement["subject"][0], statement["predicate"]
        assert subj["digest"]["sha256"] == sha
        assert subj["name"] == f"appconfig://{APP}/{PROFILE}/43"
        assert p["environment"]["id"] == "prod"
        assert p["policy"]["digest"] == "pd1"
        assert str(p["baseline"]["version"]) == "42"
        assert p["purpose"] in ("deploy", "repair", "rollback")
        assert datetime.strptime(p["expiresAt"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) >= \
            datetime.now(timezone.utc)
        if p["verificationResult"] == "REVIEW_REQUIRED":
            assert any(isinstance(a, dict) and a.get("approver") and a.get("approver") != p.get("requester")
                       for a in p.get("approvals") or [])
        else:
            assert p["verificationResult"] == "PASS"
        assert (p.get("deployment") or {}).get("strategyId") == "lin20-5m"


@pytest.mark.parametrize("field", ["find_attestation", "current_state", "consume_intent", "strategy_allowed"])
def test_a_failing_dependency_refuses(field):
    w, _ = _world()

    def boom(*a, **k):
        raise RuntimeError("dependency down")

    setattr(w.deps, field, boom)
    assert isinstance(_gate(_event(w), w.deps), KasautiRefusal)
