"""Rule tiers T0-T3 and the rule lifecycle (§7.7, rule record §10.7).

Tiers say what a violation does:

    T0 declared          blocks; no override (change the contract instead)
    T1 structural-mined  blocks; a non-author approver may override -> REVIEW_REQUIRED
    T2 replay-confirmed  blocks; no override (break-glass only)
    T3 advisory          never blocks

States say whether a rule is in force: PROPOSED -> ADVISORY -> ENFORCED ->
SUSPENDED -> RETIRED. Only ENFORCED rules apply their tier; any other state is
advisory at most. Any move that reduces enforcement (leaving ENFORCED, a tier
demotion, a lapse) is a weakening and goes through the policy-change API
(kasauti.policyapi.api.PolicyStore.transition_rule), never silently.
"""

from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field
from typing import Any

TIERS: dict[str, dict[str, Any]] = {
    "T0": {"blocks": True, "override": None},
    "T1": {"blocks": True, "override": "review"},
    "T2": {"blocks": True, "override": "break-glass"},
    "T3": {"blocks": False, "override": None},
}
TIER_STRENGTH = {"T3": 0, "T1": 1, "T2": 2, "T0": 3}       # T1 is the only overridable blocking tier

STATES = ("PROPOSED", "ADVISORY", "ENFORCED", "SUSPENDED", "RETIRED")
TRANSITIONS: dict[str, frozenset[str]] = {
    "PROPOSED": frozenset({"ADVISORY", "ENFORCED", "RETIRED"}),
    "ADVISORY": frozenset({"ENFORCED", "SUSPENDED", "RETIRED"}),
    "ENFORCED": frozenset({"ADVISORY", "SUSPENDED", "RETIRED"}),
    "SUSPENDED": frozenset({"ENFORCED", "ADVISORY", "RETIRED"}),
    "RETIRED": frozenset(),
}
# Families §7.7 allows for T1: near-zero false positives by construction.
T1_FAMILIES = frozenset({"emptiness", "cardinality", "uniqueness", "structural"})
T1_MIN_SUPPORT = 5
REVALIDATE_DAYS, REVALIDATE_VERSIONS = 30, 20
PROVISIONAL_DAYS = 14
DAY = 86400.0


class RuleError(ValueError):
    """A rule definition or transition breaks the lifecycle rules."""


@dataclass
class Rule:
    rule_id: str
    profile: str
    tier: str
    family: str
    target: str
    definition: dict[str, Any]
    provenance: dict[str, Any]                      # {"source": "contract:<file@rev>" | "mined:<run>" | "incident:<id>"}
    confidence: dict[str, Any] = field(default_factory=dict)   # support_versions, violations, causal
    state: str = "PROPOSED"
    version: int = 1
    owner: str | None = None
    provisional_until: float | None = None
    revalidated_at: float | None = None
    versions_since_revalidation: int = 0
    flagged: list[dict[str, Any]] = field(default_factory=list)
    audit: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.tier not in TIERS:
            raise RuleError(f"unknown tier {self.tier}")
        if self.state not in STATES:
            raise RuleError(f"unknown state {self.state}")

    # ---- what a violation does ---------------------------------------------------
    def effect(self, *, overridden: bool = False) -> str:
        if self.state != "ENFORCED" or not TIERS[self.tier]["blocks"]:
            return "PASS"
        if overridden:
            if TIERS[self.tier]["override"] != "review":
                raise RuleError(f"{self.tier} rule {self.rule_id} cannot be overridden")
            return "REVIEW_REQUIRED"
        return "BLOCKED"

    # ---- promotion criteria ------------------------------------------------------
    def eligibility(self) -> list[str]:
        """Reasons this rule may not be ENFORCED in its tier (empty = eligible)."""
        src = str(self.provenance.get("source", ""))
        conf = self.confidence
        problems = []
        if src.startswith("llm-draft:"):
            # A drafted rule enforces only by being written into the contract (T0), reviewed like code.
            problems.append("a model-drafted rule is never enforced directly; add it to the contract")
        if self.tier == "T0" and not src.startswith("contract:"):
            problems.append("T0 rules come from a declared contract")
        if self.tier == "T1":
            if self.family not in T1_FAMILIES:
                problems.append(f"family {self.family} is not allowed in T1")
            if int(conf.get("support_versions", 0)) < T1_MIN_SUPPORT:
                problems.append(f"T1 needs support from >= {T1_MIN_SUPPORT} good versions")
            if int(conf.get("violations", 1)) != 0:
                problems.append("T1 needs zero historical violations")
        if self.tier == "T2" and not (conf.get("causal") and int(conf.get("violations", 1)) == 0):
            problems.append("T2 needs causal confirmation by replay and no violation on any good version")
        return problems

    def due_for_revalidation(self, now: float) -> bool:
        if self.tier != "T1" or self.state != "ENFORCED":
            return False
        stale = self.revalidated_at is None or now - self.revalidated_at >= REVALIDATE_DAYS * DAY
        return stale or self.versions_since_revalidation >= REVALIDATE_VERSIONS

    def record(self) -> dict[str, Any]:
        return copy.deepcopy(asdict(self))


def weakens(rule: Rule, to_state: str, to_tier: str) -> bool:
    """Does moving `rule` to (to_state, to_tier) reduce enforcement?"""
    was_enforced, is_enforced = rule.state == "ENFORCED", to_state == "ENFORCED"
    if was_enforced and not is_enforced:
        return True
    if was_enforced and TIER_STRENGTH[to_tier] < TIER_STRENGTH[rule.tier]:
        return True
    return to_state == "RETIRED" and rule.state != "PROPOSED"


def check_transition(rule: Rule, to_state: str, to_tier: str) -> None:
    if to_state not in STATES or to_tier not in TIERS:
        raise RuleError(f"unknown state or tier {to_state}/{to_tier}")
    if to_state != rule.state and to_state not in TRANSITIONS[rule.state]:
        raise RuleError(f"{rule.rule_id}: {rule.state} -> {to_state} is not a lifecycle transition")
    if to_state == rule.state and to_tier == rule.tier:
        raise RuleError(f"{rule.rule_id}: nothing to change")
    if to_state == "ENFORCED":
        candidate = copy.copy(rule)
        candidate.tier = to_tier
        problems = candidate.eligibility()
        if problems:
            raise RuleError(f"{rule.rule_id} cannot be ENFORCED as {to_tier}: {'; '.join(problems)}")


def revalidate(rule: Rule, *, version: Any, good: bool, violated: bool, now: float) -> str:
    """Re-check a mined rule on a new version. A good version that violates it is flagged, never demoted here."""
    if good and violated:
        rule.flagged.append({"at": now, "version": version, "why": "violated by a version later shown good"})
        return "FLAGGED"
    if good:
        rule.confidence["support_versions"] = int(rule.confidence.get("support_versions", 0)) + 1
        rule.versions_since_revalidation += 1
    return "OK"


def apply_rules(findings: list[dict[str, Any]], rules: dict[str, Rule],
                overrides: frozenset[str] = frozenset()) -> list[dict[str, Any]]:
    """Set each finding's effect from its rule's tier and state; T1 overrides become REVIEW_REQUIRED."""
    out = []
    for finding in findings:
        rule = rules.get(finding.get("id", ""))
        if rule is None:
            out.append(finding)
            continue
        overridden = rule.rule_id in overrides and rule.tier == "T1"
        out.append({**finding, "tier": rule.tier, "rule_state": rule.state, "rule_version": rule.version,
                    "effect": rule.effect(overridden=overridden), **({"overridden": True} if overridden else {})})
    return out
