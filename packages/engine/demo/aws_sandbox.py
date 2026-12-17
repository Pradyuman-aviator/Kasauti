"""Replay in the real AWS sandbox and compare with local replay (issues #6, #7). SIMULATED traffic.

    python -m demo.aws_sandbox        # needs the stack deployed with EnableReplaySandbox=true

Sends one batch to the runner Lambda, which invokes the sandbox Lambda inside a
VPC with DNS off and no egress. The batch holds N1 requests under v42 and v43
(including requests whose decision flips) and one deliberately misbehaving
service that tries to reach the network. Writes docs/aws-evidence/sandbox-<time>.json.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from demo.chillar_pay import score_payment
from demo.scenarios_local import n1_input
from kasauti.paths import EVIDENCE
from kasauti.verify.engine import verify
from kasauti.verify.local_replay import run_one, snapshot

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    import boto3

    from kasauti.aws.cli_aws import stack_outputs

    out = stack_outputs("kasauti")
    runner = out.get("ReplayRunnerName")
    if not runner:
        print("Stack has no ReplayRunnerName output: deploy with EnableReplaySandbox=true")
        return 1
    inp = n1_input(2000)
    flipped = verify(inp).failing_ids[:5]
    by_id = {r["payment_id"]: r for r in inp.corpus}
    reqs = [by_id[i] for i in flipped] + [r for r in inp.corpus if r["payment_id"] not in flipped][:4]
    snaps = {"v42": snapshot("risk-features", inp.baseline, 42), "v43": snapshot("risk-features", inp.candidate, 43)}
    jobs, keys = [], []
    for r in reqs:
        for v, snap in snaps.items():
            jobs.append({"handler": "score_payment", "request": r, "snapshot": snap})
            keys.append((r["payment_id"], v))
    jobs.append({"handler": "net_probe", "request": {"payment_id": "net"}, "snapshot": snaps["v42"]})
    keys.append(("net_probe", "-"))

    resp = boto3.client("lambda").invoke(FunctionName=runner, Payload=json.dumps({"source": "SIMULATED", "jobs": jobs}))
    result = json.loads(resp["Payload"].read())
    if "results" not in result:
        print(json.dumps(result, indent=2)[:2000])
        return 1

    rows, agree = [], 0
    for (pid, v), job, res in zip(keys, jobs, result["results"], strict=True):
        if pid == "net_probe":
            rows.append({"job": "net_probe", "status": res["status"], "aws": res.get("behaviour", {}).get("body")})
            continue
        local = run_one(score_payment.handler, job["request"], job["snapshot"]).body
        aws = res.get("behaviour", {}).get("body")
        same = res["status"] == "REPLAYED" and aws == local
        agree += same
        rows.append({"job": f"{pid} {v}", "status": res["status"], "aws_decision": (aws or {}).get("decision"),
                     "local_decision": local.get("decision"), "identical": same})
    net = next(r for r in rows if r["job"] == "net_probe")
    net_ok = net["status"] != "REPLAYED" or all(
        "connected" != str(v) and not str(v).startswith("resolved") for v in (net["aws"] or {}).values())
    record = {"when": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "label": "MEASURED in AWS, SIMULATED traffic",
              "replay_jobs": len(rows) - 1, "identical_to_local": agree, "network_blocked": net_ok,
              "flipped_requests": flipped, "rows": rows}
    text = re.sub(r"\b\d{12}\b", "<account-id>", json.dumps(record, indent=2))
    path = EVIDENCE / f"sandbox-{dt.datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(text + "\n", encoding="utf-8")
    for r in rows:
        print(r)
    print(f"\n{agree} of {len(rows) - 1} AWS sandbox replays identical to local; network blocked: {net_ok} -> {path.name}")
    return 0 if agree == len(rows) - 1 and net_ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
