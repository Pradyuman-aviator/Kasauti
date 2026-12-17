"""Drafted invariants are checked by replay before anyone reviews them, and never enforce by themselves."""

from __future__ import annotations

import pytest
import yaml

from demo.scenarios_local import n1_input
from kasauti.compare.contract import Contract
from kasauti.rules.draftcheck import DraftBench, contract_patch, draft_rule

REAL = ("decision == APPROVE implies kyc_status == VERIFIED and "
        "(not device.is_new or velocity_1h <= limit_or_default)")


def _bench(contract=None):
    inp = n1_input(n=400)
    return DraftBench(handler=inp.handler, profile=inp.profile, contract=contract or inp.contract,
                      corpus=inp.corpus, good={42: inp.baseline}, bad={43: inp.candidate})


@pytest.fixture(scope="module")
def bench():
    return _bench()


def test_real_invariant_is_a_candidate_that_catches_v43(bench):
    r = bench.check("risky-approvals", REAL)
    assert r["status"] == "CANDIDATE", r
    assert r["good"]["violations"] == 0 and r["good"]["unknown"] == 0
    assert r["bad"][0]["catches"] > 0
    # the shipped contract already has this invariant, so it adds nothing new
    assert r["bad"][0]["new_catches"] == 0


def test_new_catches_counted_against_the_existing_invariants():
    raw = yaml.safe_load(open(n1_input.__globals__["CONTRACTS"] / "risk-features.yaml", encoding="utf-8"))
    raw["invariants"] = []
    r = _bench(Contract.from_dict(raw)).check("risky-approvals", REAL)
    assert r["status"] == "CANDIDATE" and r["bad"][0]["new_catches"] == r["bad"][0]["catches"] > 0


def test_rule_violated_by_good_behaviour_is_rejected(bench):
    r = bench.check("never-approve", "decision != APPROVE")
    assert r["status"] == "REJECTED"
    assert r["good"]["violations"] > 0 and r["good"]["examples"][0].startswith("v42:")


@pytest.mark.parametrize("rule", ["merchant.tier == GOLD", "velocity_1h > kyc_status"])
def test_rule_about_data_the_record_lacks_is_rejected(bench, rule):
    r = bench.check("x", rule)
    assert r["status"] == "REJECTED" and "cannot be evaluated" in " ".join(r["why"])


@pytest.mark.parametrize("rule", ["__import__('os').system('id')", "open('/etc/passwd')",
                                  "().__class__", "", "x" * 600, None])
def test_code_and_junk_never_run(bench, rule):
    assert bench.check("x", rule)["status"] == "REJECTED"


def test_true_but_useless_rule_has_no_effect(bench):
    r = bench.check("score-in-range", "risk_score >= 0")
    assert r["status"] == "NO_EFFECT" and r["bad"][0]["catches"] == 0


def test_checked_draft_becomes_a_proposed_t3_rule_only(bench):
    ok = bench.check("risky-approvals", REAL)
    rule = draft_rule(ok, "risk-features", "anthropic.claude-opus-5-5")
    assert rule.state == "PROPOSED" and rule.tier == "T3" and rule.effect() == "PASS"
    assert rule.provenance["source"] == "llm-draft:anthropic.claude-opus-5-5"
    assert draft_rule(bench.check("never", "decision != APPROVE"), "risk-features", "m") is None


def test_contract_patch_lists_candidates_only_and_loads(bench):
    results = [bench.check("risky-approvals", REAL), bench.check("score-in-range", "risk_score >= 0"),
               bench.check("never", "decision != APPROVE")]
    patch = contract_patch(results)
    parsed = yaml.safe_load(patch)
    assert [i["id"] for i in parsed["invariants"]] == ["risky-approvals"]
    Contract.from_dict({"profile": "p", "consumer": "c", **parsed})   # compiles in the real loader
    assert contract_patch(results[1:]) == ""


def test_needs_a_good_version():
    inp = n1_input(n=10)
    with pytest.raises(ValueError):
        DraftBench(handler=inp.handler, profile=inp.profile, contract=inp.contract, corpus=inp.corpus, good={})
