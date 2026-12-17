"""Policy-change API (§7.7): the only way to change contracts, rules and authorizations.

Rules enforced here:
- Agent roles may not use this API at all (their permission boundary denies it).
- Intended critical changes and scope authorizations need a human authorizer
  with MFA, different from the author and from any role the author can assume.
- No silent weakening: a weakening needs a principal other than the author of
  any pending change it would unblock, a reason, and an audit record.
- A principal with a pending change on a profile cannot weaken that profile's
  contract at all.
- Every change, stronger or weaker, changes the policy digest, which
  invalidates earlier attestations (§9.5).
- Rules (tiers T0-T3, lifecycle states) live here too: proposing a mined rule
  enforces nothing; promoting needs a human; any transition that reduces
  enforcement is a weakening and follows the weakening procedure.
- `attestable` is the last gate before signing: the verdict must allow it, any
  review approval must come from an allowed approver, and the policy digest
  must still be the one pinned when verification started.
"""

from __future__ import annotations

import copy
import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any

from kasauti.compare.contract import Contract
from kasauti.rules.lifecycle import (
    DAY,
    PROVISIONAL_DAYS,
    Rule,
    RuleError,
    apply_rules,
    check_transition,
    weakens,
)


@dataclass(frozen=True)
class Principal:
    role: str
    human: bool
    mfa: bool = False
    can_assume: frozenset[str] = frozenset()


class PolicyRefusal(Exception):
    pass


@dataclass
class PolicyStore:
    contracts: dict[str, dict[str, Any]]                  # profile -> contract dict
    pending: dict[str, dict[str, Any]] = field(default_factory=dict)   # change_id -> {author, profile, state}
    audit: list[dict[str, Any]] = field(default_factory=list)
    intent_authorizations: dict[str, dict[str, Any]] = field(default_factory=dict)
    rules: dict[str, Rule] = field(default_factory=dict)
    overrides: dict[str, dict[str, Any]] = field(default_factory=dict)      # "change:rule" -> T1 override

    def digest(self) -> str:
        policy: dict[str, Any] = {"contracts": self.contracts, "intents": self.intent_authorizations}
        if self.rules:
            policy["rules"] = {rid: {k: v for k, v in r.record().items() if k not in ("audit", "flagged")}
                               for rid, r in self.rules.items()}
        blob = json.dumps(policy, sort_keys=True, default=str)
        return hashlib.sha256(blob.encode()).hexdigest()

    def snapshot(self) -> dict[str, Any]:
        return {"digest": self.digest(), "contracts": copy.deepcopy(self.contracts)}

    # -- helpers ---------------------------------------------------------------
    def _audit(self, who: Principal, action: str, **kw: Any) -> None:
        self.audit.append({"at": time.time(), "by": who.role, "action": action, **kw})

    @staticmethod
    def _require_human(p: Principal, what: str) -> None:
        if not p.human:
            raise PolicyRefusal(f"agent role {p.role} may not {what} (permission boundary)")
        if not p.mfa:
            raise PolicyRefusal(f"{what} requires MFA")

    @staticmethod
    def _independent(authorizer: Principal, change: dict[str, Any]) -> None:
        author_role = change["author"]
        if (
            authorizer.role == author_role
            or author_role in authorizer.can_assume
            or authorizer.role in change.get("author_can_assume", ())
        ):
            raise PolicyRefusal(f"{authorizer.role} is not independent of the author {author_role}")

    # -- operations ------------------------------------------------------------
    def register_change(self, change_id: str, author: Principal, profile: str, intents: list[dict[str, Any]]) -> None:
        if change_id in self.pending:
            raise PolicyRefusal(f"Change {change_id} is already registered")
        self.pending[change_id] = {
            "author": author.role, "author_can_assume": author.can_assume,
            "profile": profile, "intents": copy.deepcopy(intents), "state": "PENDING",
        }

    def authorize_intent(self, change_id: str, intent_id: str, authorizer: Principal, reason: str,
                         expires_at: float | None = None) -> dict[str, Any]:
        self._require_human(authorizer, "authorize an intended change")
        ch = self.pending.get(change_id)
        if ch is None or ch["state"] != "PENDING":
            raise PolicyRefusal("Authorization requires a pending change")
        self._independent(authorizer, ch)
        if not any(intent["id"] == intent_id for intent in ch["intents"]):
            raise PolicyRefusal("Authorization requires a registered intent")
        if not reason.strip() or (expires_at is not None and not expires_at > time.time()):
            raise PolicyRefusal("Authorization requires a written reason and an expiry in the future when supplied")
        rec = {"change": change_id, "intent": intent_id, "authorized_by": authorizer.role, "mfa": True,
               "reason": reason, "expires_at": expires_at}
        self.intent_authorizations[f"{change_id}:{intent_id}"] = rec
        self._audit(authorizer, "authorize_intent", change=change_id, intent=intent_id, reason=reason)
        return dict(rec)

    def _check_weakener(self, profile: str, who: Principal, reason: str) -> None:
        self._require_human(who, "weaken policy")
        if not reason.strip():
            raise PolicyRefusal("a weakening needs a written reason")
        for cid, ch in self.pending.items():
            if ch["profile"] == profile and ch["state"] == "PENDING":
                try:
                    self._independent(who, ch)
                except PolicyRefusal as error:
                    raise PolicyRefusal(f"{who.role} is linked to pending change {cid} and cannot weaken its contract") from error

    def _mark_weakened(self, profile: str, by: str) -> None:
        for ch in self.pending.values():
            if ch["profile"] == profile and ch["state"] == "PENDING":
                ch.setdefault("weakened_after_proposal", []).append(by)

    def weaken(self, profile: str, who: Principal, reason: str, mutate: Any) -> str:
        """Apply a weakening (``mutate(contract_dict)``). Returns the new policy digest."""
        self._check_weakener(profile, who, reason)
        before = self.digest()
        candidate = copy.deepcopy(self.contracts[profile])
        mutate(candidate)
        Contract.from_dict(candidate)
        self.contracts[profile] = candidate
        self._mark_weakened(profile, who.role)
        self._audit(who, "weaken", profile=profile, reason=reason, before=before, after=self.digest())
        return self.digest()

    def strengthen(self, profile: str, who: Principal, mutate: Any, reason: str = "") -> str:
        self._require_human(who, "strengthen policy")
        old = self.contracts[profile]
        candidate = copy.deepcopy(old)
        mutate(candidate)
        editable = {"invariants", "permitted_changes"}
        if (
            {k: v for k, v in candidate.items() if k not in editable}
            != {k: v for k, v in old.items() if k not in editable}
            or any(invariant not in (candidate.get("invariants") or []) for invariant in old.get("invariants") or [])
            or any(permission not in (old.get("permitted_changes") or []) for permission in candidate.get("permitted_changes") or [])
        ):
            raise PolicyRefusal("A strengthening may only add invariants or remove standing permissions")
        Contract.from_dict(candidate)
        self.contracts[profile] = candidate
        self._audit(who, "strengthen", profile=profile, reason=reason)
        return self.digest()

    def review_constraints(self, change_id: str) -> dict[str, Any]:
        """Used by re-verification: a weakening after proposal forces REVIEW_REQUIRED
        with an approver who is neither the author nor any weakener."""
        ch = self.pending[change_id]
        weakeners = ch.get("weakened_after_proposal", [])
        return {"force_review": bool(weakeners), "excluded_approvers": [ch["author"], *weakeners]}

    def change_request_for_verification(self, change_id: str) -> dict[str, Any]:
        """Build verifier input from registered intents and unexpired approvals."""
        change = self.pending.get(change_id)
        if change is None or change["state"] != "PENDING":
            raise PolicyRefusal("Verification requires a pending change")
        now = time.time()
        intents = copy.deepcopy(change["intents"])
        for intent in intents:
            approval = self.intent_authorizations.get(f"{change_id}:{intent['id']}")
            active = approval is not None and (approval["expires_at"] is None or approval["expires_at"] > now)
            intent["authorized"] = active
            intent["authorization"] = approval["authorized_by"] if active else None
        return {"id": change_id, "intents": intents, **self.review_constraints(change_id)}

    # -- rules: tiers and lifecycle (§7.7) -----------------------------------------
    def propose_rule(self, rule: Rule, by: str = "kasauti-miner") -> dict[str, Any]:
        """Add a rule as PROPOSED. It enforces nothing until a human promotes it."""
        if rule.rule_id in self.rules:
            raise PolicyRefusal(f"rule {rule.rule_id} already exists")
        if rule.state != "PROPOSED":
            raise PolicyRefusal("new rules enter as PROPOSED")
        rule = copy.deepcopy(rule)
        rule.audit.append({"at": time.time(), "by": by, "change": "created", "reason": rule.provenance.get("source"),
                           "new": {"state": rule.state, "tier": rule.tier}})
        self.rules[rule.rule_id] = rule
        self.audit.append({"at": time.time(), "by": by, "action": "propose_rule", "rule": rule.rule_id})
        return rule.record()

    def transition_rule(self, rule_id: str, who: Principal, reason: str, *, state: str | None = None,
                        tier: str | None = None, provisional_days: float | None = None) -> str:
        """Move a rule through its lifecycle. Returns the new policy digest.

        A move that reduces enforcement is a weakening: human with MFA, a reason, and
        no link to a pending change on the rule's profile; pending changes are then
        marked "policy weakened after the change was proposed".
        """
        rule = self.rules.get(rule_id)
        if rule is None:
            raise PolicyRefusal(f"unknown rule {rule_id}")
        to_state, to_tier = state or rule.state, tier or rule.tier
        try:
            check_transition(rule, to_state, to_tier)
        except RuleError as error:
            raise PolicyRefusal(str(error)) from None
        weakening = weakens(rule, to_state, to_tier)
        if weakening:
            self._check_weakener(rule.profile, who, reason)
        else:
            self._require_human(who, "change a rule")
            if not reason.strip():
                raise PolicyRefusal("a rule change needs a written reason")
        self._apply_rule_move(rule, who.role, reason, to_state, to_tier, weakening, provisional_days)
        return self.digest()

    def _apply_rule_move(self, rule: Rule, by: str, reason: str, to_state: str, to_tier: str, weakening: bool,
                         provisional_days: float | None = None) -> None:
        before, now = self.digest(), time.time()
        old = {"state": rule.state, "tier": rule.tier}
        rule.state, rule.tier, rule.version = to_state, to_tier, rule.version + 1
        rule.provisional_until = now + provisional_days * DAY if provisional_days else (
            rule.provisional_until if to_state == "ENFORCED" else None)
        if to_state == "ENFORCED":
            rule.revalidated_at, rule.versions_since_revalidation = now, 0
        rule.audit.append({"at": now, "by": by, "change": "weaken" if weakening else "strengthen", "reason": reason,
                           "old": old, "new": {"state": to_state, "tier": to_tier}})
        if weakening:
            self._mark_weakened(rule.profile, by)
        self.audit.append({"at": now, "by": by, "action": "weaken_rule" if weakening else "change_rule",
                           "rule": rule.rule_id, "reason": reason, "before": before, "after": self.digest()})

    def enforce_incident_rule(self, rule_id: str, who: Principal, reason: str) -> str:
        """Incident-derived T2 rules enter ENFORCED (provisional) for 14 days (§7.7)."""
        rule = self.rules[rule_id]
        if not str(rule.provenance.get("source", "")).startswith("incident:") or rule.tier != "T2":
            raise PolicyRefusal("only causally confirmed incident rules enter as provisional T2")
        return self.transition_rule(rule_id, who, reason, state="ENFORCED", provisional_days=PROVISIONAL_DAYS)

    def confirm_rule(self, rule_id: str, owner: Principal, reason: str) -> str:
        rule = self.rules[rule_id]
        self._require_human(owner, "confirm a provisional rule")
        if rule.provisional_until is None:
            raise PolicyRefusal(f"{rule_id} is not provisional")
        before = self.digest()
        rule.provisional_until, rule.owner, rule.version = None, owner.role, rule.version + 1
        rule.audit.append({"at": time.time(), "by": owner.role, "change": "confirmed", "reason": reason})
        self.audit.append({"at": time.time(), "by": owner.role, "action": "confirm_rule", "rule": rule_id,
                           "before": before, "after": self.digest()})
        return self.digest()

    def lapse_provisional(self, now: float | None = None) -> list[str]:
        """Unconfirmed provisional rules lapse to ADVISORY: an audited weakening, never silent."""
        now = time.time() if now is None else now
        lapsed = []
        for rule in self.rules.values():
            if rule.state == "ENFORCED" and rule.provisional_until is not None and now >= rule.provisional_until:
                self._apply_rule_move(rule, "kasauti-lifecycle", "provisional period ended without owner confirmation",
                                      "ADVISORY", rule.tier, True)
                lapsed.append(rule.rule_id)
        return lapsed

    def override_t1(self, change_id: str, rule_id: str, approver: Principal, reason: str) -> dict[str, Any]:
        """A T1 violation may be overridden by an independent human; it becomes REVIEW_REQUIRED, recorded."""
        self._require_human(approver, "override a T1 rule")
        ch = self.pending.get(change_id)
        if ch is None or ch["state"] != "PENDING":
            raise PolicyRefusal("An override requires a pending change")
        self._independent(approver, ch)
        rule = self.rules.get(rule_id)
        if rule is None or rule.tier != "T1":
            raise PolicyRefusal(f"{rule_id} is not a T1 rule; T0 and T2 cannot be overridden")
        if not reason.strip():
            raise PolicyRefusal("an override needs a written reason")
        rec = {"change": change_id, "rule": rule_id, "rule_version": rule.version, "by": approver.role,
               "reason": reason, "at": time.time()}
        self.overrides[f"{change_id}:{rule_id}"] = rec
        self._audit(approver, "override_t1", change=change_id, rule=rule_id, reason=reason)
        return dict(rec)

    def judge_findings(self, change_id: str, findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Apply rule tiers, states and this change's T1 overrides to static findings."""
        overridden = frozenset(rec["rule"] for key, rec in self.overrides.items() if key.startswith(f"{change_id}:"))
        return apply_rules(findings, self.rules, overridden)

    # -- the last gate before signing ---------------------------------------------
    def attestable(self, change_id: str, pinned_digest: str, verdict: str,
                   approval: Principal | None = None) -> dict[str, Any]:
        """Policy facts to bind into the attestation, or a refusal.

        No attestation is issued when the verdict is not PASS/REVIEW_REQUIRED, when
        the policy changed after verification pinned it (re-verify first), or when a
        REVIEW_REQUIRED approval comes from the author or anyone who weakened the policy.
        """
        if change_id not in self.pending:
            raise PolicyRefusal(f"unknown change {change_id}")
        if pinned_digest != self.digest():
            raise PolicyRefusal("policy changed after verification started; re-verify under the current policy")
        if verdict not in ("PASS", "REVIEW_REQUIRED"):
            raise PolicyRefusal(f"no attestation for a {verdict} verdict")
        rc = self.review_constraints(change_id)
        approvals = []
        if verdict == "REVIEW_REQUIRED" or rc["force_review"]:
            if approval is None:
                raise PolicyRefusal("REVIEW_REQUIRED needs an approval")
            self._require_human(approval, "approve a change")
            self._independent(approval, self.pending[change_id])
            if approval.role in rc["excluded_approvers"]:
                raise PolicyRefusal(f"{approval.role} may not approve: author or weakener of this change's policy")
            approvals.append({"by": approval.role, "at": time.time()})
        overrides = [rec for key, rec in self.overrides.items() if key.startswith(f"{change_id}:")]
        return {"policy": {"digest": self.digest()}, "approvals": approvals, "overrides": overrides,
                "authorizations": [rec for key, rec in self.intent_authorizations.items()
                                   if key.startswith(f"{change_id}:")]}
