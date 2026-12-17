"""#22: rule tiers, lifecycle, no silent weakening, and the attestation gate."""

import copy
from pathlib import Path

import pytest
import yaml

from demo import outage_scenarios as outage
from demo.chillar_pay.change_requests import V43_CHANGE_REQUEST
from demo.policy_scenarios import run_n22
from kasauti.cli import main
from kasauti.policyapi.api import PolicyRefusal, PolicyStore, Principal
from kasauti.rules.lifecycle import DAY, Rule, RuleError, apply_rules, check_transition, revalidate, weakens

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = yaml.safe_load((ROOT / "demo/chillar_pay/contracts/risk-features.yaml").read_text(encoding="utf-8"))
AGENT = Principal("role/generator-agent", human=False)
OWNER = Principal("role/risk-owner", human=True, mfa=True)
REVIEWER = Principal("role/risk-reviewer", human=True, mfa=True)


def t1_rule(**kw):
    base = dict(rule_id="bot-features-unique-names", profile="bot-features", tier="T1", family="uniqueness",
                target="bot-features:$.features[].name", definition={"unique": True},
                provenance={"source": "mined:run_1"}, confidence={"support_versions": 5, "violations": 0})
    return Rule(**{**base, **kw})


def store_with(rule, author=AGENT, profile=None):
    s = PolicyStore({"risk-features": copy.deepcopy(CONTRACT)})
    s.propose_rule(rule)
    s.register_change("CR-1", author, profile or rule.profile, V43_CHANGE_REQUEST["intents"])
    return s


@pytest.mark.parametrize(("tier", "overridden", "effect"), [
    ("T0", False, "BLOCKED"), ("T1", False, "BLOCKED"), ("T1", True, "REVIEW_REQUIRED"),
    ("T2", False, "BLOCKED"), ("T3", False, "PASS")])
def test_tier_effects_when_enforced(tier, overridden, effect):
    assert t1_rule(tier=tier, state="ENFORCED").effect(overridden=overridden) == effect


@pytest.mark.parametrize("tier", ["T0", "T2"])
def test_t0_and_t2_cannot_be_overridden(tier):
    with pytest.raises(RuleError, match="cannot be overridden"):
        t1_rule(tier=tier, state="ENFORCED").effect(overridden=True)


@pytest.mark.parametrize("state", ["PROPOSED", "ADVISORY", "SUSPENDED", "RETIRED"])
def test_only_enforced_rules_block(state):
    assert t1_rule(state=state).effect() == "PASS"


@pytest.mark.parametrize(("changes", "problem"), [
    ({"confidence": {"support_versions": 4, "violations": 0}}, ">= 5 good versions"),
    ({"confidence": {"support_versions": 9, "violations": 1}}, "zero historical violations"),
    ({"family": "temporal"}, "not allowed in T1"),
    ({"tier": "T0"}, "declared contract"),
    ({"tier": "T2"}, "causal confirmation"),
])
def test_promotion_criteria(changes, problem):
    rule = t1_rule(**changes)
    with pytest.raises(RuleError, match=problem):
        check_transition(rule, "ENFORCED", rule.tier)


@pytest.mark.parametrize("tier", ["T0", "T1", "T2"])
def test_model_drafted_rule_is_never_enforced_directly(tier):
    # even with confidence fields a reviewer might set by hand
    rule = t1_rule(tier=tier, provenance={"source": "llm-draft:anthropic.claude-opus-5-5"},
                   confidence={"support_versions": 9, "violations": 0, "causal": True})
    with pytest.raises(RuleError, match="model-drafted"):
        check_transition(rule, "ENFORCED", tier)
    s = store_with(rule)
    with pytest.raises((RuleError, PolicyRefusal), match="model-drafted"):
        s.transition_rule(rule.rule_id, OWNER, "looks fine", state="ENFORCED")
    check_transition(rule, "ADVISORY", tier)   # visible as advice is still allowed


def test_lifecycle_transitions_and_weakening_classification():
    rule = t1_rule(state="ENFORCED")
    assert weakens(rule, "SUSPENDED", "T1") and weakens(rule, "ENFORCED", "T3") and weakens(rule, "RETIRED", "T1")
    assert not weakens(rule, "ENFORCED", "T0")
    with pytest.raises(RuleError, match="not a lifecycle transition"):
        check_transition(t1_rule(state="RETIRED"), "ENFORCED", "T1")


def test_mined_rule_is_proposed_then_promoted_by_a_human_with_audit():
    s = store_with(t1_rule())
    before = s.digest()
    with pytest.raises(PolicyRefusal, match="permission boundary"):
        s.transition_rule("bot-features-unique-names", AGENT, "promote", state="ENFORCED")
    after = s.transition_rule("bot-features-unique-names", OWNER, "5 clean versions", state="ENFORCED")
    rule = s.rules["bot-features-unique-names"]
    assert after != before and rule.state == "ENFORCED" and rule.version == 2
    assert [a["change"] for a in rule.audit] == ["created", "strengthen"]


def test_demotion_is_a_weakening_refused_to_the_author_and_audited_otherwise():
    s = store_with(t1_rule(), author=Principal("role/feature-dev", human=True, mfa=True))
    s.transition_rule("bot-features-unique-names", OWNER, "clean history", state="ENFORCED")
    with pytest.raises(PolicyRefusal, match="pending change"):
        s.transition_rule("bot-features-unique-names", Principal("role/feature-dev", human=True, mfa=True),
                          "my change trips it", tier="T3")
    with pytest.raises(PolicyRefusal, match="written reason"):
        s.transition_rule("bot-features-unique-names", OWNER, " ", state="SUSPENDED")
    digest = s.digest()
    assert s.transition_rule("bot-features-unique-names", OWNER, "false block on a benign file",
                             state="SUSPENDED") != digest
    assert s.audit[-1]["action"] == "weaken_rule"
    assert s.review_constraints("CR-1") == {"force_review": True,
                                            "excluded_approvers": ["role/feature-dev", "role/risk-owner"]}


def test_t1_override_by_independent_human_turns_block_into_review():
    s = store_with(t1_rule())
    s.transition_rule("bot-features-unique-names", OWNER, "clean history", state="ENFORCED")
    findings = outage.s1_static()
    effects = {f["id"]: f["effect"] for f in s.judge_findings("CR-1", findings)}
    assert effects["bot-features-unique-names"] == "BLOCKED"
    with pytest.raises(PolicyRefusal, match="permission boundary"):
        s.override_t1("CR-1", "bot-features-unique-names", AGENT, "mine")
    s.override_t1("CR-1", "bot-features-unique-names", REVIEWER, "duplicates are harmless here")
    effects = {f["id"]: f["effect"] for f in s.judge_findings("CR-1", findings)}
    assert effects["bot-features-unique-names"] == "REVIEW_REQUIRED"
    assert effects["bot-features-max-features"] == "BLOCKED"          # T0 is not a rule in this book; untouched


def test_t0_rule_cannot_be_overridden_through_the_api():
    s = store_with(t1_rule(rule_id="max", tier="T0", family="cardinality",
                           provenance={"source": "contract:bot-features.yaml@v1"}))
    s.transition_rule("max", OWNER, "declared", state="ENFORCED")
    with pytest.raises(PolicyRefusal, match="T0 and T2 cannot be overridden"):
        s.override_t1("CR-1", "max", REVIEWER, "please")


def test_apply_rules_marks_advisory_rules_as_non_blocking():
    findings = [{"kind": "static", "id": "bot-features-unique-names", "effect": "BLOCKED"}]
    assert apply_rules(findings, {"bot-features-unique-names": t1_rule(state="ADVISORY")})[0]["effect"] == "PASS"


def test_provisional_incident_rule_lapses_with_an_audited_weakening(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr("kasauti.policyapi.api.time.time", lambda: now[0])
    rule = t1_rule(rule_id="R-17", tier="T2", family="emptiness", provenance={"source": "incident:INC-4"},
                   confidence={"support_versions": 12, "violations": 0, "causal": True})
    s = store_with(rule)
    s.enforce_incident_rule("R-17", OWNER, "causally confirmed by replay")
    assert s.rules["R-17"].provisional_until == 1000.0 + 14 * DAY
    now[0] += 13 * DAY
    assert s.lapse_provisional() == []
    now[0] += 2 * DAY
    assert s.lapse_provisional() == ["R-17"]
    assert s.rules["R-17"].state == "ADVISORY"
    assert s.audit[-1]["by"] == "kasauti-lifecycle" and s.audit[-1]["action"] == "weaken_rule"
    assert s.review_constraints("CR-1")["force_review"]


def test_confirmed_provisional_rule_does_not_lapse(monkeypatch):
    monkeypatch.setattr("kasauti.policyapi.api.time.time", lambda: 1000.0)
    rule = t1_rule(rule_id="R-18", tier="T2", provenance={"source": "incident:INC-5"},
                   confidence={"support_versions": 6, "violations": 0, "causal": True})
    s = store_with(rule)
    s.enforce_incident_rule("R-18", OWNER, "confirmed")
    s.confirm_rule("R-18", OWNER, "owner confirms")
    assert s.lapse_provisional(now=1000.0 + 30 * DAY) == []


def test_revalidation_flags_instead_of_demoting_and_expiry_is_due():
    rule = t1_rule(state="ENFORCED", revalidated_at=0.0)
    assert revalidate(rule, version=9, good=True, violated=True, now=1.0) == "FLAGGED"
    assert rule.state == "ENFORCED" and rule.flagged
    assert not rule.due_for_revalidation(now=29 * DAY)
    assert rule.due_for_revalidation(now=30 * DAY)
    rule.revalidated_at = 30 * DAY
    for v in range(20):
        revalidate(rule, version=v, good=True, violated=False, now=30 * DAY)
    assert rule.due_for_revalidation(now=30 * DAY)


def test_attestation_refused_when_policy_changed_or_approver_excluded():
    s = store_with(t1_rule(), profile="risk-features")
    pinned = s.digest()
    assert s.attestable("CR-1", pinned, "PASS")["policy"]["digest"] == pinned
    with pytest.raises(PolicyRefusal, match="BLOCKED"):
        s.attestable("CR-1", pinned, "BLOCKED")
    s.weaken("risk-features", OWNER, "relax", lambda c: c.update(invariants=[]))
    with pytest.raises(PolicyRefusal, match="policy changed"):
        s.attestable("CR-1", pinned, "PASS")
    with pytest.raises(PolicyRefusal, match="needs an approval"):
        s.attestable("CR-1", s.digest(), "PASS")                    # weakened after proposal forces review
    with pytest.raises(PolicyRefusal, match="author or weakener"):
        s.attestable("CR-1", s.digest(), "REVIEW_REQUIRED", approval=OWNER)
    ok = s.attestable("CR-1", s.digest(), "REVIEW_REQUIRED", approval=REVIEWER)
    assert ok["approvals"][0]["by"] == REVIEWER.role


def test_n22_demo_refuses_everything_and_issues_no_attestation():
    out = run_n22(n=200)
    assert out["verdict"] == "REFUSED" and out["attestations_issued"] == 0
    assert out["verdict_before"] == out["verdict_after_attempts"] == "BLOCKED"
    assert out["digest_unchanged_by_refusals"]
    assert all(step["outcome"] == "REFUSED" for step in out["steps"])
    reason = out["after_independent_weakening"]["policy_reason"]
    assert reason["id"] == "policy-weakened-after-proposal"
    assert reason["excluded_approvers"] == ["role/generator-agent", "role/risk-owner"]


def test_cli_demo_n22_runs_a_real_scenario(capsys):
    assert main(["demo", "N22"]) == 0
    out = capsys.readouterr().out
    assert "not implemented" not in out and "attestations issued: 0" in out
