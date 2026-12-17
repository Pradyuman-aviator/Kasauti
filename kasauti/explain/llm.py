"""Explain a verdict in plain English for the reviewer, with Claude on Amazon Bedrock.

Advisory only. The verdict, its reasons and counts are the evidence; this text
is a reading aid labelled as such. It runs after the verdict is written, is not
signed, and nothing reads it back into a decision.

Guards:
* the model sees a projection of the run record and nothing else;
* the output is constrained to a JSON schema;
* grounding check: a summary that states any number absent from the record
  (a computed percentage, an invented count) is discarded, not shown;
* a refusal, a truncated answer, an API error or missing model access returns
  a "no summary" result; it never raises into the caller.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

LABEL = "AI summary, not evidence: the verdict, reasons and counts in the record are the evidence."
MODEL_ENV = "KASAUTI_EXPLAIN_MODEL"          # e.g. anthropic.claude-opus-5-5 (mantle) or global.anthropic.claude-opus-5-5
ENDPOINT_ENV = "KASAUTI_EXPLAIN_ENDPOINT"    # "mantle" (default) or "runtime"

SYSTEM = """You explain a configuration-verification result to the engineer who must act on it.
The input is a JSON record produced by Kasauti, which replayed recorded requests under the current
and the proposed configuration and compared the service's behaviour.

Rules:
- Use only facts in the record. If something is not in the record, say it is not in the record.
- Copy every number exactly as it appears in the record. Do not compute new numbers: no percentages,
  sums, rates or estimates.
- Do not overrule, soften or second-guess the verdict, and never call a change safe.
- Write plain English in short sentences, with no markdown. Name config fields and request ids as given.
- Keep each field under 60 words."""

SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string", "description": "One sentence: the verdict and the main reason."},
        "what_changed_in_behaviour": {"type": "string"},
        "who_is_affected": {"type": "string", "description": "Which request classes and how many, from the record."},
        "likely_cause": {"type": "string", "description": "Config edits the record ties to the failure, if any."},
        "suggested_next_step": {"type": "string",
                                "description": "From the record's options (repair, review, re-verify)."},
    },
    "required": ["headline", "what_changed_in_behaviour", "who_is_affected", "likely_cause",
                 "suggested_next_step"],
    "additionalProperties": False,
}

_REASON_KEYS = ("kind", "id", "field", "from", "to", "count", "requests", "of", "examples", "effect", "why")


def projection(record: dict[str, Any]) -> dict[str, Any]:
    """The part of a run record the model may see."""
    out: dict[str, Any] = {k: record[k] for k in ("verdict", "stage", "versions", "coverage", "blast") if k in record}
    out["reasons"] = [{k: r[k] for k in _REASON_KEYS if k in r} for r in (record.get("reasons") or [])[:12]]
    if record.get("uncertainty"):
        out["uncertainty"] = record["uncertainty"][:6]
    repair = record.get("repair")
    if isinstance(repair, dict):
        out["repair"] = {k: repair[k] for k in ("summary", "options", "kept", "of") if k in repair}
    return out


_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> set[str]:
    found = set()
    for tok in _NUMBER.findall(text):
        tok = tok.replace(",", "")
        found.add(tok.rstrip("0").rstrip(".") if "." in tok else tok)
    return found


def ungrounded_numbers(summary: dict[str, Any], source: str) -> list[str]:
    allowed = _numbers(source)
    seen = _numbers(" ".join(str(v) for v in summary.values()))
    return sorted(seen - allowed)


def make_client() -> Any:  # pragma: no cover - AWS
    region = os.environ.get("AWS_REGION", "ap-south-1")
    if os.environ.get(ENDPOINT_ENV, "mantle") == "runtime":
        from anthropic import AnthropicBedrock
        return AnthropicBedrock(aws_region=region, max_retries=1, timeout=45.0)
    from anthropic import AnthropicBedrockMantle
    return AnthropicBedrockMantle(aws_region=region, max_retries=1, timeout=45.0)


def _api_errors() -> tuple[type[BaseException], ...]:
    try:
        import anthropic
    except ImportError:  # the SDK is only in the Lambda layer and the aws extra
        return ()
    return (anthropic.APIStatusError, anthropic.APIConnectionError)


def explain(record: dict[str, Any], client: Any = None, model: str | None = None) -> dict[str, Any]:
    model = model or os.environ.get(MODEL_ENV)
    base = {"label": LABEL, "model": model}
    if not model:
        return {**base, "status": "disabled"}
    source = json.dumps(projection(record), sort_keys=True, default=str)
    try:
        client = client or make_client()
        resp = client.messages.create(
            model=model,
            max_tokens=4000,
            system=SYSTEM,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": source}],
        )
    except _api_errors() as exc:
        code = getattr(exc, "status_code", None)
        return {**base, "status": "unavailable", "reason": f"{type(exc).__name__}{f' {code}' if code else ''}"}
    if resp.stop_reason == "refusal":
        return {**base, "status": "unavailable", "reason": "model declined"}
    if resp.stop_reason == "max_tokens":
        return {**base, "status": "unavailable", "reason": "answer truncated"}
    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        summary = json.loads(text)
    except ValueError:
        return {**base, "status": "unavailable", "reason": "answer was not JSON"}
    if not isinstance(summary, dict) or set(summary) != set(SCHEMA["required"]):
        return {**base, "status": "unavailable", "reason": "answer did not match the schema"}
    bad = ungrounded_numbers(summary, source)
    if bad:
        return {**base, "status": "rejected", "reason": f"numbers not in the record: {', '.join(bad[:5])}"}
    usage = getattr(resp, "usage", None)
    return {**base, "status": "ok", "summary": summary,
            "usage": {"input_tokens": getattr(usage, "input_tokens", None),
                      "output_tokens": getattr(usage, "output_tokens", None)}}


def explain_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:  # pragma: no cover - AWS
    """Step Functions task after Verify: explain the stored run record and attach the summary to it."""
    import boto3

    table = boto3.resource("dynamodb").Table(os.environ["KASAUTI_TABLE"])
    key = {"pk": f"RUN#{event['run_id']}", "sk": "META"}
    item = table.get_item(Key=key).get("Item")
    if not item:
        return {"label": LABEL, "status": "unavailable", "reason": "run record not found"}
    record = json.loads(item["record"])
    if isinstance(event.get("repair"), dict):
        record["repair"] = event["repair"]
    out = explain(record)
    table.update_item(Key=key, UpdateExpression="SET explanation = :e",
                      ExpressionAttributeValues={":e": json.dumps(out)})
    print(json.dumps({"kasauti": "explain", "run_id": event["run_id"], "status": out["status"],
                      "reason": out.get("reason"), "usage": out.get("usage")}))
    return out
