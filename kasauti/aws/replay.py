"""Bounded Lambda batch interface for synthetic fork replay."""

from __future__ import annotations

import json
import os
from typing import Any

from demo.chillar_pay import net_probe, price_quote, score_payment
from kasauti.capture.tape import TapeEntry, TapeMiss
from kasauti.sandbox import isolation_probe
from kasauti.sandbox.local import SandboxChildError, SandboxOutputLimit, SandboxTimeout, replay_one

MAX_JOBS = 20
MAX_REQUEST_BYTES = 5 * 1024 * 1024
MAX_JOB_RESULT_BYTES = 192 * 1024
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
HANDLERS = {
    "score_payment": score_payment.handler,
    "price_quote": price_quote.handler,
    "net_probe": net_probe.handler,
    "isolation_probe": isolation_probe.handler,
}


def _batch(event: dict[str, Any]) -> list[dict[str, Any]]:
    jobs = event.get("jobs")
    if event.get("source") != "SIMULATED" or not isinstance(jobs, list) or not 1 <= len(jobs) <= MAX_JOBS:
        raise ValueError(f"Expected a SIMULATED batch containing one to {MAX_JOBS} jobs")
    return jobs


def sandbox_batch_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    results = []
    for job in _batch(event):
        if not isinstance(job, dict):
            results.append({"status": "INVALID"})
            continue
        handler = HANDLERS.get(job["handler"]) if isinstance(job.get("handler"), str) else None
        request, snapshot = job.get("request"), job.get("snapshot")
        if handler is None or not isinstance(request, dict) or not isinstance(snapshot, dict):
            results.append({"status": "INVALID"})
            continue
        try:
            tape = tuple(TapeEntry(**entry) for entry in job.get("tape", []))
        except TypeError:
            results.append({"status": "INVALID"})
            continue
        try:
            behaviour = replay_one(handler, request, snapshot, tape=tape, output_bytes=MAX_JOB_RESULT_BYTES)
        except TapeMiss:
            results.append({"status": "TAPE_MISS"})
        except SandboxTimeout:
            results.append({"status": "TIMEOUT"})
        except SandboxOutputLimit:
            results.append({"status": "OUTPUT_LIMIT"})
        except SandboxChildError:
            results.append({"status": "CHILD_ERROR"})
        else:
            results.append({"status": "REPLAYED", "behaviour": behaviour.to_json()})
    return {"source": "SIMULATED", "results": results}


def runner_handler(
    event: dict[str, Any],
    context: Any = None,
    *,
    lambda_client: Any = None,
) -> dict[str, Any]:
    jobs = _batch(event)
    payload = json.dumps(event, separators=(",", ":"), allow_nan=False).encode()
    if len(payload) > MAX_REQUEST_BYTES:
        raise ValueError("Sandbox batch exceeds the runner payload limit")
    if lambda_client is None:
        import boto3
        from botocore.config import Config

        lambda_client = boto3.client("lambda", config=Config(read_timeout=100, retries={"total_max_attempts": 1}))
    response = lambda_client.invoke(
        FunctionName=os.environ["KASAUTI_SANDBOX_FUNCTION"],
        InvocationType="RequestResponse",
        Payload=payload,
    )
    with response["Payload"] as stream:
        if response.get("FunctionError") or response.get("StatusCode") != 200:
            raise RuntimeError("Sandbox Lambda invocation failed")
        raw = stream.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise RuntimeError("Sandbox Lambda response exceeded the runner payload limit")
    try:
        result = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise RuntimeError("Sandbox Lambda returned invalid JSON") from error
    if (not isinstance(result, dict) or result.get("source") != "SIMULATED"
        or not isinstance(result.get("results"), list) or len(result["results"]) != len(jobs)):
        raise RuntimeError("Sandbox Lambda returned an invalid batch result")
    return result
