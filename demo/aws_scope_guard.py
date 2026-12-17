"""Run the runtime scope guard end to end in AWS and write the evidence (#23).

    AWS_PROFILE=kasauti python -m demo.aws_scope_guard

Seeds a SIMULATED inventory (40 merchants, 400 mandates, 120 in SELECTED) into
the stack's MandatesTable, then drives ScopeAttestFunction, CleanupFunction and
ScopeGuardFunction through the scenarios below. Every count in the output is
read back from DynamoDB (MEASURED on SIMULATED data). Writes
docs/aws-evidence/scope-guard-<timestamp>.json with the account ID masked.
"""

from __future__ import annotations

import json
import random
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import boto3

from kasauti.scopeguard.attestation import plan_version

STACK = "kasauti"
OUT = Path(__file__).resolve().parents[1] / "docs" / "aws-evidence"
PLAN_A = [f"md{i:05d}" for i in (3, 10, 17, 24, 42, 55, 61, 77, 88, 100)]
PLAN_D = [f"md{i:05d}" for i in range(110, 115)]


def plan(ids: list[str]) -> dict[str, Any]:
    return {"selected_status": "SELECTED", "pending_delete": ids, "delete_merchants": []}


class Run:
    def __init__(self) -> None:
        cfn = boto3.client("cloudformation")
        outs = {o["OutputKey"]: o["OutputValue"] for o in cfn.describe_stacks(StackName=STACK)["Stacks"][0]["Outputs"]}
        self.o = outs
        self.ddb = boto3.client("dynamodb")
        self.lam = boto3.client("lambda")
        self.table = outs["MandatesTableName"]
        self.steps: list[dict[str, Any]] = []

    def invoke(self, fn_key: str, payload: dict[str, Any]) -> tuple[dict[str, Any], float]:
        t = time.perf_counter()
        resp = self.lam.invoke(FunctionName=self.o[fn_key], Payload=json.dumps(payload).encode())
        ms = (time.perf_counter() - t) * 1000
        out = json.loads(resp["Payload"].read())
        if resp.get("FunctionError"):
            raise RuntimeError(f"{fn_key} failed: {out}")
        return out, ms

    def step(self, name: str, **data: Any) -> None:
        print(f"\n== {name}")
        for k, v in data.items():
            print(f"   {k}: {v}")
        self.steps.append({"step": name, **data})

    def set_status(self, ids: list[str], status: str) -> None:
        for mid in ids:
            self.ddb.update_item(TableName=self.table, Key={"id": {"S": mid}}, UpdateExpression="SET #s = :s",
                                 ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":s": {"S": status}})

    def counts(self) -> dict[str, int]:
        c: dict[str, int] = {}
        kwargs: dict[str, Any] = {"TableName": self.table, "ConsistentRead": True}
        while True:
            page = self.ddb.scan(**kwargs)
            for it in page["Items"]:
                if it["type"]["S"] == "mandate":
                    c[it["status"]["S"]] = c.get(it["status"]["S"], 0) + 1
            if "LastEvaluatedKey" not in page:
                return dict(sorted(c.items()))
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def seed(self) -> None:
        kwargs: dict[str, Any] = {"TableName": self.table, "ProjectionExpression": "id"}
        old = []
        while True:
            page = self.ddb.scan(**kwargs)
            old += [it["id"]["S"] for it in page["Items"]]
            if "LastEvaluatedKey" not in page:
                break
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
        res = boto3.resource("dynamodb").Table(self.table)
        with res.batch_writer() as w:
            for i in old:
                w.delete_item(Key={"id": i})
        rng = random.Random(23)
        merchants = [f"m{i:03d}" for i in range(40)]
        with res.batch_writer() as w:
            for m in merchants:
                w.put_item(Item={"id": m, "type": "merchant", "status": "ACTIVE"})
            for i in range(400):
                w.put_item(Item={"id": f"md{i:05d}", "type": "mandate", "status": "SELECTED" if i < 120 else "ACTIVE",
                                 "parent": rng.choice(merchants)})


def main() -> None:
    r = Run()
    authz = {"authz_id": f"AZ-{int(time.time())}", "max_targets_abs": 12, "authorized_by": "role/ops-lead"}
    author = "role/cleanup-agent"

    r.seed()
    r.step("0. Seeded SIMULATED inventory", mandates=r.counts(), merchants=40)

    out, ms = r.invoke("ScopeAttestFunctionName", {"plan": plan([]), "authorization": authz, "author": author})
    r.step("1. Scope verify the buggy plan (empty pending_delete = every SELECTED mandate)",
           verdict=out["verdict"], message=out["message"], grant_signed=out["run_id"] is not None, ms=round(ms))

    out, ms = r.invoke("ScopeAttestFunctionName", {"plan": plan(PLAN_A), "authorization": authz, "author": author})
    run_a = out["run_id"]
    r.step("2. Scope verify plan A (10 listed mandates)", verdict=out["verdict"], message=out["message"],
           run_id=run_a, plan_version=out["plan_version"][:12], ms=round(ms))

    r.set_status(["md00042"], "ACTIVE")                       # customer re-enabled one target after verification
    r.set_status([f"md{i:05d}" for i in range(150, 180)], "SELECTED")   # 30 new matches entered the selector
    r.step("3. Drift after verification", reactivated="md00042", newly_selected=30, mandates=r.counts())

    out, ms = r.invoke("CleanupFunctionName", {"run_id": run_a, "plan": plan([]), "probe_direct_write": "md00000"})
    b = out["body"]
    r.step("4. The buggy plan reaches the job anyway (holding plan A's grant)",
           attempted=b["attempted"]["cancelled"], executed=b["executed"], guard=b["guard_decisions"],
           job_role_direct_write=b["direct_write_by_job_role"], mandates=r.counts(), ms=round(ms))

    pa = plan_version(plan(PLAN_A))
    out, ms = r.invoke("ScopeGuardFunctionName", {"run_id": run_a, "plan_version": pa, "action": "cancel_mandate",
                                                  "target_id": "md00042"})
    r.step("5. Guard asked to cancel the re-enabled target", allowed=out["allowed"], reason=out["reason"], ms=round(ms))

    out, ms = r.invoke("CleanupFunctionName", {"run_id": run_a, "plan": plan(PLAN_A)})
    b = out["body"]
    r.step("6. Plan A runs as verified", attempted=b["attempted"]["cancelled"], executed=b["executed"],
           guard=b["guard_decisions"], mandates=r.counts(), ms=round(ms))

    out, ms = r.invoke("ScopeGuardFunctionName", {"run_id": run_a, "plan_version": pa, "action": "cancel_mandate",
                                                  "target_id": "md00150"})
    r.step("7. Rogue call: a newly selected mandate, with plan A's grant and version",
           allowed=out["allowed"], reason=out["reason"], ms=round(ms))

    out, _ = r.invoke("ScopeAttestFunctionName", {"plan": plan(PLAN_D), "authorization": authz, "author": author})
    run_d = out["run_id"]
    out2, ms = r.invoke("CleanupFunctionName", {"run_id": run_d, "plan": plan(PLAN_D)})
    b = out2["body"]
    r.step("8. Plan D (5 more mandates) under the same authorization (12 targets in all)",
           verify=out["message"], executed=b["executed"], guard=b["guard_decisions"], mandates=r.counts(), ms=round(ms))

    r.ddb.update_item(TableName=r.o["TableName"], Key={"pk": {"S": "SCOPESTATE#cleanup-plan"}, "sk": {"S": "CURRENT"}},
                      UpdateExpression="SET revoked = list_append(if_not_exists(revoked, :e), :r)",
                      ExpressionAttributeValues={":e": {"L": []}, ":r": {"L": [{"S": f"att_{run_d}"}]}})
    out, ms = r.invoke("ScopeGuardFunctionName", {"run_id": run_d, "plan_version": plan_version(plan(PLAN_D)),
                                                  "action": "cancel_mandate", "target_id": PLAN_D[-1]})
    r.step("9. Plan D's grant revoked, then its last target retried", allowed=out["allowed"], reason=out["reason"],
           ms=round(ms))

    final = r.counts()
    r.step("10. Final inventory", mandates=final)

    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    record = {"label": "MEASURED in AWS on a SIMULATED inventory", "region": boto3.session.Session().region_name,
              "authorization": authz, "plan_a": PLAN_A, "plan_d": PLAN_D, "steps": r.steps}
    text = re.sub(r"\b\d{12}\b", "<account-id>", json.dumps(record, indent=2, default=str))
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"scope-guard-{ts}.json"
    path.write_text(text + "\n", encoding="utf-8")
    print(f"\nwrote {path}")


if __name__ == "__main__":
    main()
