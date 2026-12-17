"""Check a drafted invariant against recorded traffic before any person reviews it (§7.7).

A draft, from a person or a language model, is a string in the contract
expression language. It is checked deterministically, by replay:

1. it parses in the safe expression language (kasauti.compare.expr);
2. replayed under every known-good config version, it holds on every recorded
   request; a draft that a good version violates would block good behaviour;
3. it can be evaluated: if more than MAX_UNKNOWN of the good contexts cannot
   evaluate it (an unknown name, a type error), it is about data the record
   does not have;
4. under each known-bad version it is reported with the requests it catches
   (holds under the baseline, fails under the bad version) and how many of
   those no existing invariant catches.

Outcome: REJECTED (a check in 1-3 failed), NO_EFFECT (passes but catches
nothing known), or CANDIDATE. No outcome enforces anything: a passing draft
becomes a PROPOSED T3 rule (draft_rule) and a contract snippet a person may
choose to add (contract_patch). Only the contract, reviewed like code, blocks.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

import yaml

from kasauti.compare.contract import Contract
from kasauti.compare.expr import ExprError, compile_expr, evaluate
from kasauti.rules.lifecycle import Rule
from kasauti.verify.engine import request_id
from kasauti.verify.local_replay import Handler, run_one, snapshot

MAX_UNKNOWN = 0.01      # share of good contexts a draft may fail to evaluate
MAX_EXAMPLES = 5
MAX_RULE_CHARS = 500


def _check(compiled: Any, ctx: Mapping[str, Any]) -> bool | None:
    try:
        return bool(evaluate(compiled, ctx))
    except Exception:
        return None


@dataclass
class DraftBench:
    """Replays the corpus once per config version, then checks any number of drafts."""
    handler: Handler
    profile: str
    contract: Contract
    corpus: list[dict[str, Any]]
    good: dict[Any, dict[str, Any]]                  # version -> config; the first is the baseline
    bad: dict[Any, dict[str, Any]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.good:
            raise ValueError("a draft needs at least one known-good config version to be checked against")
        self.ids = [request_id(r, i) for i, r in enumerate(self.corpus)]
        self._ctx = {("good", v): self._contexts(v, cfg) for v, cfg in self.good.items()}
        self._ctx.update({("bad", v): self._contexts(v, cfg) for v, cfg in self.bad.items()})
        self.baseline = next(iter(self.good))
        # Requests each bad version is already caught on by the contract's own invariants.
        self._existing = {v: self._caught(lambda ctx: [inv.check(ctx) for inv in self.contract.invariants], v)
                          for v in self.bad}

    def _contexts(self, version: Any, cfg: dict[str, Any]) -> list[dict[str, Any] | None]:
        snap = snapshot(self.profile, cfg, version)
        out: list[dict[str, Any] | None] = []
        for req in self.corpus:
            b = run_one(self.handler, req, snap)
            out.append(None if b.exception else self.contract.context(req, b.body, cfg))
        return out

    def _caught(self, results: Any, bad_version: Any) -> set[int]:
        """Request indexes where some check held under the baseline and does not hold under the bad version."""
        base, bad = self._ctx[("good", self.baseline)], self._ctx[("bad", bad_version)]
        caught = set()
        for i, (cb, cx) in enumerate(zip(base, bad, strict=True)):
            if cb is None or cx is None:     # a crash is the crash detector's finding, not the rule's
                continue
            if any(hb is True and hx is not True for hb, hx in zip(results(cb), results(cx), strict=True)):
                caught.add(i)
        return caught

    def check(self, rule_id: str, rule: str) -> dict[str, Any]:
        out: dict[str, Any] = {"id": rule_id, "rule": rule, "label": "MEASURED", "why": []}
        if not isinstance(rule, str) or not rule.strip() or len(rule) > MAX_RULE_CHARS:
            return {**out, "status": "REJECTED", "why": [f"a rule is a non-empty expression of at most {MAX_RULE_CHARS} characters"]}
        try:
            compiled = compile_expr(rule)
        except ExprError as error:
            return {**out, "status": "REJECTED", "why": [f"does not parse in the contract language: {error}"]}

        violations: list[str] = []
        unknown = evaluated = 0
        for v in self.good:
            for i, ctx in enumerate(self._ctx[("good", v)]):
                if ctx is None:
                    continue
                evaluated += 1
                held = _check(compiled, ctx)
                if held is None:
                    unknown += 1
                elif not held:
                    violations.append(f"v{v}:{self.ids[i]}")
        out["good"] = {"versions": [str(v) for v in self.good], "contexts": evaluated,
                       "violations": len(violations), "unknown": unknown, "examples": violations[:MAX_EXAMPLES]}
        if violations:
            out["why"].append(f"violated by known-good behaviour on {len(violations)} of {evaluated} replays")
        if evaluated == 0 or unknown > MAX_UNKNOWN * evaluated:
            out["why"].append(f"cannot be evaluated on {unknown} of {evaluated} replays (unknown names or types)")
        if out["why"]:
            return {**out, "status": "REJECTED"}

        out["bad"] = []
        for v in self.bad:
            caught = self._caught(lambda ctx: [_check(compiled, ctx)], v)
            new = caught - self._existing[v]
            out["bad"].append({"version": str(v), "catches": len(caught), "new_catches": len(new),
                               "examples": [self.ids[i] for i in sorted(caught)][:MAX_EXAMPLES]})
        if not any(b["catches"] for b in out["bad"]):
            out["why"].append("holds on all good replays but catches nothing in the known-bad versions given")
            return {**out, "status": "NO_EFFECT"}
        return {**out, "status": "CANDIDATE"}


def draft_rule(result: dict[str, Any], profile: str, source: str) -> Rule | None:
    """A checked draft as a PROPOSED T3 rule (never blocks). None if it was rejected."""
    if result.get("status") not in ("CANDIDATE", "NO_EFFECT"):
        return None
    return Rule(
        rule_id=f"draft:{result['id']}", profile=profile, tier="T3", family="invariant", target="response",
        definition={"rule": result["rule"]},
        provenance={"source": f"llm-draft:{source}", "check": {k: result[k] for k in ("status", "good", "bad")}},
        confidence={"support_versions": len(result["good"]["versions"]), "violations": 0,
                    "catches": sum(b["catches"] for b in result["bad"])},
    )


def contract_patch(results: list[dict[str, Any]]) -> str:
    """YAML for the `invariants:` list of a contract, for a person to review and add. CANDIDATE drafts only."""
    items = [{"id": r["id"], "rule": r["rule"], "category": "other", "overridable": True}
             for r in results if r.get("status") == "CANDIDATE"]
    if not items:
        return ""
    head = "# Drafted, then checked by replay: holds on every good replay. Review before adding.\n"
    return head + yaml.safe_dump({"invariants": items}, sort_keys=False, allow_unicode=True)
