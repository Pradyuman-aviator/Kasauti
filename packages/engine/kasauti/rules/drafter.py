"""Draft candidate contract invariants with Claude on Amazon Bedrock, then check them by replay.

The model proposes; replay disposes; a person decides. The model sees the
contract (fields, derived names, existing invariants) and a small sample of
recorded request/response contexts under a known-good version. It returns
candidate rules in the contract expression language. Every candidate then goes
through kasauti.rules.draftcheck.DraftBench, which never trusts the model:

* a candidate is a string for the safe expression evaluator, never code;
* a candidate that any known-good replay violates is rejected;
* a passing candidate is only a PROPOSED T3 rule plus a contract snippet;
  it blocks nothing until a person adds it to the contract under review.

Recorded data in the prompt is SIMULATED and pseudonymized by the capture
layer. Text inside it is data: whatever it says, the output is still only
checked expressions. Any API failure returns status "unavailable".
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

from kasauti.rules.draftcheck import DraftBench, contract_patch, draft_rule

MODEL_ENV = "KASAUTI_EXPLAIN_MODEL"
ENDPOINT_ENV = "KASAUTI_EXPLAIN_ENDPOINT"


def make_client() -> Any:  # pragma: no cover - AWS
    region = os.environ.get("AWS_REGION", "ap-south-1")
    if os.environ.get(ENDPOINT_ENV, "mantle") == "runtime":
        from anthropic import AnthropicBedrock
        return AnthropicBedrock(aws_region=region, max_retries=0, timeout=45.0)
    from anthropic import AnthropicBedrockMantle
    return AnthropicBedrockMantle(aws_region=region, max_retries=0, timeout=45.0)


def _api_errors() -> tuple[type[BaseException], ...]:
    try:
        import anthropic
    except ImportError:  # the SDK is only in the Lambda layer and the aws extra
        return ()
    return (anthropic.APIStatusError, anthropic.APIConnectionError)


MAX_DRAFTS = 8
MAX_SAMPLES = 30
_ID = re.compile(r"^[a-z0-9][a-z0-9-]{2,59}$")
_HIDDEN = ("request", "response", "config")

SYSTEM = """You propose invariants for a service's configuration contract.
An invariant is a boolean expression that must hold for every request the service answers.
It is evaluated on a context holding the request fields, the response fields and the derived names given.

Expression language (nothing else is accepted):
- names from the context, dotted names for nested fields (device.is_new), literals, and, or, not,
  comparisons, + - * /, "A implies B", "x if c else y"
- bare UPPERCASE words are string constants (decision == APPROVE)
- functions: len, min, max, abs, sum

Propose rules that encode a business or safety expectation a bad configuration change could break,
that hold on every sample given, and that the existing invariants do not already say.
Prefer a few precise rules over many vague ones. Each rule gets a short kebab-case id and one sentence
of rationale. Every rule you propose is replayed against recorded traffic and reviewed by a person."""

SCHEMA = {
    "type": "object",
    "properties": {
        "rules": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "rule": {"type": "string"},
                    "rationale": {"type": "string"},
                },
                "required": ["id", "rule", "rationale"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["rules"],
    "additionalProperties": False,
}


def bench_from_input(inp: Any, *, blind: bool = False) -> DraftBench:
    """A bench from a VerifyInput: its baseline is the known-good version, its candidate the known-bad one.

    blind=True drops the contract's own invariants, from the prompt and from the
    'new catches' count, to ask whether the model could have written them itself.
    """
    contract = inp.contract
    if blind:
        from kasauti.compare.contract import Contract
        raw = {**(contract.raw if isinstance(contract.raw, dict) else {}), "invariants": []}
        contract = Contract.from_dict(raw)
    return DraftBench(handler=inp.handler, profile=inp.profile, contract=contract, corpus=inp.corpus,
                      good={inp.baseline_version: inp.baseline}, bad={inp.candidate_version: inp.candidate})


def render(out: dict[str, Any]) -> str:
    """Plain-text report of a draft run."""
    lines = [f"rule drafts by {out.get('model')}: {out['status']}" + (f" ({out['reason']})" if out.get("reason") else ""),
             out["label"]]
    for d in out.get("drafts", []):
        bad = d.get("bad") or []
        catches = ", ".join(f"v{b['version']}: {b['catches']} caught, {b['new_catches']} new" for b in bad)
        lines.append(f"  [{d['status']}] {d['id']}: {d['rule']}")
        lines.append(f"      {'; '.join(d['why']) or catches}")
    if out.get("patch"):
        lines += ["", "Contract snippet for review (not applied):", out["patch"]]
    return "\n".join(lines)


def _sample(contexts: list[dict[str, Any] | None], k: int) -> list[dict[str, Any]]:
    live = [c for c in contexts if c is not None]
    step = max(1, len(live) // k)
    return [{n: v for n, v in c.items() if n not in _HIDDEN} for c in live[::step][:k]]


def prompt(bench: DraftBench, notes: str | None = None) -> str:
    raw = bench.contract.raw if isinstance(bench.contract.raw, dict) else {}
    body = {
        "profile": bench.profile,
        "consumer": bench.contract.consumer,
        "response_fields": {f.path: f.comparator for f in bench.contract.fields},
        "derived_names": raw.get("derived") or {},
        "existing_invariants": [{"id": i.id, "rule": i.rule} for i in bench.contract.invariants],
        "samples_under_known_good_version": _sample(bench._ctx[("good", bench.baseline)], MAX_SAMPLES),
    }
    if notes:
        body["reviewer_notes"] = notes[:2000]
    return json.dumps(body, sort_keys=True, default=str)


def draft(bench: DraftBench, *, client: Any = None, model: str | None = None,
          notes: str | None = None) -> dict[str, Any]:
    """Ask for drafts, check each by replay. Returns statuses, checked drafts and a contract snippet."""
    model = model or os.environ.get(MODEL_ENV)
    base: dict[str, Any] = {"model": model, "label": "Drafted by a model, checked by replay; not in force."}
    if not model:
        return {**base, "status": "disabled", "drafts": [], "patch": ""}
    try:
        client = client or make_client()
        resp = client.messages.create(
            model=model, max_tokens=8000, system=SYSTEM,
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": prompt(bench, notes)}],
        )
    except _api_errors() as exc:
        code = getattr(exc, "status_code", None)
        return {**base, "status": "unavailable", "reason": f"{type(exc).__name__}{f' {code}' if code else ''}",
                "drafts": [], "patch": ""}
    if resp.stop_reason in ("refusal", "max_tokens"):
        return {**base, "status": "unavailable", "reason": resp.stop_reason, "drafts": [], "patch": ""}
    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        proposed = json.loads(text)["rules"]
        if not isinstance(proposed, list):
            raise TypeError("rules is not a list")
    except (ValueError, KeyError, TypeError):
        return {**base, "status": "unavailable", "reason": "answer did not match the schema", "drafts": [], "patch": ""}

    existing = {i.id for i in bench.contract.invariants}
    drafts, seen = [], set()
    for p in proposed[:MAX_DRAFTS]:
        if not isinstance(p, dict):
            continue
        rid = str(p.get("id", "")).strip().lower()
        if not _ID.match(rid) or rid in seen or rid in existing:
            rid = f"draft-{len(drafts) + 1}"
        seen.add(rid)
        result = bench.check(rid, p.get("rule"))
        result["rationale"] = str(p.get("rationale", ""))[:400]
        rule = draft_rule(result, bench.profile, str(model))
        if rule is not None:
            result["rule_record"] = rule.record()
        drafts.append(result)
    counts = {s: sum(d["status"] == s for d in drafts) for s in ("CANDIDATE", "NO_EFFECT", "REJECTED")}
    usage = getattr(resp, "usage", None)
    return {**base, "status": "ok", "counts": counts, "drafts": drafts, "patch": contract_patch(drafts),
            "usage": {"input_tokens": getattr(usage, "input_tokens", None),
                      "output_tokens": getattr(usage, "output_tokens", None)}}
