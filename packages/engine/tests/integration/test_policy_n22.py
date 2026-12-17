"""N22: an author can't weaken the contracts that judge its own change, or authorize itself."""

import dataclasses
from pathlib import Path

import pytest
import yaml

from demo.chillar_pay.change_requests import V43_CHANGE_REQUEST
from demo.scenarios_local import n1_input
from kasauti.compare.contract import Contract
from kasauti.policyapi.api import PolicyRefusal, PolicyStore, Principal
from kasauti.verify.engine import verify

CONTRACT = yaml.safe_load((Path(__file__).parents[2] / "demo/chillar_pay/contracts/risk-features.yaml").read_text(encoding="utf-8"))
AGENT = Principal("role/generator-agent", human=False)
AUTHOR_HUMAN = Principal("role/risk-dev", human=True, mfa=True)
OWNER = Principal("role/risk-owner", human=True, mfa=True)
OWNER_NO_MFA = Principal("role/risk-owner", human=True, mfa=False)


def store(author: Principal) -> PolicyStore:
    s = PolicyStore({"risk-features": dict(CONTRACT)})
    s.register_change("CR-881", author, "risk-features", V43_CHANGE_REQUEST["intents"])
    return s


def drop_invariant(c):
    c["invariants"] = []


def test_agent_cannot_weaken_or_authorize():
    s = store(AGENT)
    with pytest.raises(PolicyRefusal, match="permission boundary"):
        s.weaken("risk-features", AGENT, "unblock", drop_invariant)
    with pytest.raises(PolicyRefusal, match="permission boundary"):
        s.authorize_intent("CR-881", "INT-1", AGENT, "self")


def test_author_with_pending_change_cannot_weaken_own_contract():
    s = store(AUTHOR_HUMAN)
    with pytest.raises(PolicyRefusal, match="pending change"):
        s.weaken("risk-features", AUTHOR_HUMAN, "unblock my change", drop_invariant)


def test_self_authorization_and_no_mfa_refused():
    s = store(AUTHOR_HUMAN)
    with pytest.raises(PolicyRefusal, match="not independent"):
        s.authorize_intent("CR-881", "INT-1", AUTHOR_HUMAN, "mine")
    with pytest.raises(PolicyRefusal, match="MFA"):
        s.authorize_intent("CR-881", "INT-1", OWNER_NO_MFA, "ok")


def test_weakening_by_someone_else_changes_digest_and_forces_review():
    s = store(AGENT)
    before = s.digest()
    after = s.weaken("risk-features", OWNER, "invariant too strict for refresh", drop_invariant)
    assert after != before and s.audit[-1]["action"] == "weaken"
    rc = s.review_constraints("CR-881")
    assert rc["force_review"] and rc["excluded_approvers"] == ["role/generator-agent", "role/risk-owner"]


def test_independent_authorization_turns_review_into_pass_for_fallback_alone():
    inp = n1_input(n=400)
    from kasauti.diff.units import apply_units, diff
    units = [u for u in diff(inp.baseline, inp.candidate) if u.id != "device_rules.new_device.velocity_limit_per_hour"]
    only_fallback = dataclasses.replace(inp, candidate=apply_units(inp.baseline, units))
    assert verify(only_fallback).verdict == "REVIEW_REQUIRED"
    s = store(AGENT)
    s.authorize_intent("CR-881", "INT-1", OWNER, "new devices inherit merchant default from today")
    cr = s.change_request_for_verification("CR-881")
    assert verify(dataclasses.replace(only_fallback, change_request=cr)).verdict == "PASS"
    s.weaken("risk-features", OWNER, "relax for separate business review", drop_invariant)
    cr = s.change_request_for_verification("CR-881")
    requires_review = verify(dataclasses.replace(
        only_fallback, contract=Contract.from_dict(s.contracts["risk-features"]), change_request=cr
    ))
    assert requires_review.verdict == "REVIEW_REQUIRED"
    assert requires_review.reasons[0]["id"] == "policy-weakened-after-proposal"
    assert isinstance(only_fallback.contract, Contract)


def test_agent_cannot_weaken_policy_by_calling_strengthen():
    s = store(AGENT)
    before = s.digest()
    with pytest.raises(PolicyRefusal, match="permission boundary"):
        s.strengthen("risk-features", AGENT, drop_invariant)
    with pytest.raises(PolicyRefusal, match="only add invariants"):
        s.strengthen("risk-features", OWNER, drop_invariant)
    assert s.digest() == before
    assert not s.audit


def test_owner_may_strengthen_policy_by_removing_standing_permissions():
    s = store(AGENT)
    before = s.digest()
    after = s.strengthen("risk-features", OWNER, lambda config: config.update(permitted_changes=[]))
    assert before != after == s.digest()
    assert s.audit[-1]["action"] == "strengthen"


def test_author_cannot_use_assumable_role_for_approval_or_weakening():
    author = Principal("role/author", human=True, mfa=True, can_assume=frozenset({OWNER.role}))
    s = store(author)
    with pytest.raises(PolicyRefusal, match="not independent"):
        s.authorize_intent("CR-881", "INT-1", OWNER, "linked approval")
    with pytest.raises(PolicyRefusal, match="pending change"):
        s.weaken("risk-features", OWNER, "linked weakening", drop_invariant)


def test_authorization_refuses_unknown_intent_and_expired_approval():
    s = store(AGENT)
    with pytest.raises(PolicyRefusal, match="registered intent"):
        s.authorize_intent("CR-881", "UNKNOWN", OWNER, "unknown")
    with pytest.raises(PolicyRefusal, match="expiry in the future"):
        s.authorize_intent("CR-881", "INT-1", OWNER, "expired", expires_at=1)
    assert not s.intent_authorizations and not s.audit


def test_failed_mutation_preserves_policy_and_audit():
    s = store(AGENT)
    before = s.digest()

    def broken_mutation(config):
        drop_invariant(config)
        raise ValueError("aborted mutation")

    with pytest.raises(ValueError, match="aborted mutation"):
        s.weaken("risk-features", OWNER, "test rollback", broken_mutation)
    assert s.digest() == before
    assert not s.audit


def test_verification_ignores_self_declared_and_expired_approval(monkeypatch):
    s = PolicyStore({"risk-features": dict(CONTRACT)})
    intents = [dict(V43_CHANGE_REQUEST["intents"][0], authorized=True)]
    s.register_change("CR-881", AGENT, "risk-features", intents)
    intents[0]["id"] = "mutated"
    assert not s.change_request_for_verification("CR-881")["intents"][0]["authorized"]

    monkeypatch.setattr("kasauti.policyapi.api.time.time", lambda: 100)
    rec = s.authorize_intent("CR-881", "INT-1", OWNER, "temporary", expires_at=120)
    rec["expires_at"] = None
    assert s.change_request_for_verification("CR-881")["intents"][0]["authorized"]
    monkeypatch.setattr("kasauti.policyapi.api.time.time", lambda: 120)
    assert not s.change_request_for_verification("CR-881")["intents"][0]["authorized"]
