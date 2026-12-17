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
"""

from __future__ import annotations

import copy
import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any

from kasauti.compare.contract import Contract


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

    def digest(self) -> str:
        blob = json.dumps({"contracts": self.contracts, "intents": self.intent_authorizations}, sort_keys=True)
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

    def weaken(self, profile: str, who: Principal, reason: str, mutate: Any) -> str:
        """Apply a weakening (``mutate(contract_dict)``). Returns the new policy digest."""
        self._require_human(who, "weaken policy")
        if not reason.strip():
            raise PolicyRefusal("a weakening needs a written reason")
        for cid, ch in self.pending.items():
            if ch["profile"] == profile and ch["state"] == "PENDING":
                try:
                    self._independent(who, ch)
                except PolicyRefusal as error:
                    raise PolicyRefusal(f"{who.role} is linked to pending change {cid} and cannot weaken its contract") from error
        before = self.digest()
        candidate = copy.deepcopy(self.contracts[profile])
        mutate(candidate)
        Contract.from_dict(candidate)
        self.contracts[profile] = candidate
        for ch in self.pending.values():
            if ch["profile"] == profile and ch["state"] == "PENDING":
                ch.setdefault("weakened_after_proposal", []).append(who.role)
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
