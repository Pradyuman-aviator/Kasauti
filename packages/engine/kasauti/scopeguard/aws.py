"""The runtime scope guard in AWS (§7.8, #23).

Three Lambdas, three roles:

* scope_attest_handler (signer role): measures nightly_cleanup's effect on the
  live inventory and, only on PASS, signs a scope grant and stores it.
* guard_handler (guard role): the only role allowed to change the inventory.
  Before every destructive call it loads and verifies the signed grant, checks
  revocation, the target set and the plan version, takes one slot of the
  authorization budget with a DynamoDB transaction, and then acts with a
  conditional write that skips targets which changed since verification.
* cleanup_handler (job role): reads the inventory, never writes it (explicit
  IAM deny), and asks the guard for each destructive call.

The plan arrives in the cleanup event here; in production the job reads it
from AppConfig. The guard binds to the sha256 of that plan, which the job
reports. The target-set, budget and conditional-write checks do not rely on the
job reporting honestly.
"""

from __future__ import annotations

import json
import os
import uuid
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from kasauti.attest.verifier import Refused
from kasauti.scope.effect import Inventory, measure
from kasauti.scopeguard.attestation import load_grant, plan_version, scope_statement
from kasauti.scopeguard.guard import ScopeGuard

JOB = "cleanup-plan"
CASCADES = [{"from": "merchant", "to": "mandate"}]
HARD_LIMITS = {"abs": 50, "pct": 5.0}
ACTIONS = {"cancel_mandate": "mandate", "delete_merchant": "merchant"}


def _att_key(run_id: str) -> dict[str, Any]:
    return {"pk": f"SCOPEATT#{run_id}", "sk": "ENVELOPE"}


STATE_KEY = {"pk": f"SCOPESTATE#{JOB}", "sk": "CURRENT"}


# --------------------------------------------------------------------------- budget

class DynamoBudgetStore:
    """SCOPEBUDGET#<authz_id>: one item per counted target plus a counter, written in one transaction,
    so parallel workers and retries are counted once and the total never passes the limit."""

    def __init__(self, client: Any, table: str) -> None:
        self.client, self.table = client, table

    def add_target_if_absent(self, authz_id: str, target_id: str, limit: int) -> str:
        pk = {"S": f"SCOPEBUDGET#{authz_id}"}
        try:
            self.client.transact_write_items(TransactItems=[
                {"Put": {"TableName": self.table, "Item": {"pk": pk, "sk": {"S": f"T#{target_id}"}},
                         "ConditionExpression": "attribute_not_exists(pk)"}},
                {"Update": {"TableName": self.table, "Key": {"pk": pk, "sk": {"S": "COUNT"}},
                            "UpdateExpression": "ADD used :one",
                            "ConditionExpression": "attribute_not_exists(used) OR used < :limit",
                            "ExpressionAttributeValues": {":one": {"N": "1"}, ":limit": {"N": str(int(limit))}}}},
            ])
        except self.client.exceptions.TransactionCanceledException as exc:
            codes = [r.get("Code") for r in exc.response.get("CancellationReasons", [])]
            if codes[:1] == ["ConditionalCheckFailed"]:
                return "already"
            if codes[1:2] == ["ConditionalCheckFailed"]:
                return "over_budget"
            raise
        return "added"


# --------------------------------------------------------------------------- guard decision

@dataclass
class GuardDeps:
    get_envelope: Callable[[str], Any]          # run_id -> stored envelope JSON or None
    get_revoked: Callable[[], set[str]]
    public_key: Any
    budget: Any
    act: Callable[[str, str], bool]             # (action, target) -> False if its condition failed


def decide(event: dict[str, Any], deps: GuardDeps) -> dict[str, Any]:
    """One destructive call. Every path that can't be checked refuses (fail closed)."""
    action, target = event.get("action"), event.get("target_id")
    run_id, version = event.get("run_id"), event.get("plan_version")
    base = {"run_id": run_id, "action": action, "target_id": target}
    try:
        if action not in ACTIONS or not isinstance(target, str) or not isinstance(run_id, str):
            return {**base, "allowed": False, "reason": "malformed guard request"}
        envelope = deps.get_envelope(run_id)
        if envelope is None:
            return {**base, "allowed": False, "reason": "no scope grant for this run"}
        grant = load_grant(envelope, deps.public_key, job=JOB, run_id=run_id, revoked=deps.get_revoked())
        guard = ScopeGuard(grant.authorization, grant.target_set, grant.plan_version, deps.budget,
                           is_revoked=lambda: run_id in deps.get_revoked() or f"att_{run_id}" in deps.get_revoked())
        d = guard.execute(target, version, lambda: deps.act(action, target))
        return {**base, "allowed": d.allowed, "reason": d.reason}
    except Refused as exc:
        return {**base, "allowed": False, "reason": exc.reason}
    except Exception as exc:  # noqa: BLE001 - fail closed on anything unexpected
        return {**base, "allowed": False, "reason": f"check failed: {type(exc).__name__}"}


# --------------------------------------------------------------------------- AWS wiring

def _clients() -> tuple[Any, Any]:  # pragma: no cover - AWS
    import boto3
    return boto3.client("dynamodb"), boto3.client("kms")


_public_key: Any = None


def _pinned_key(kms: Any) -> Any:  # pragma: no cover - AWS
    global _public_key
    if _public_key is None:
        from kasauti.attest.verifier import load_public_key
        _public_key = load_public_key(kms.get_public_key(KeyId=os.environ["KASAUTI_SIGNER_KEY"])["PublicKey"])
    return _public_key


def _plain(key: dict[str, Any]) -> dict[str, Any]:
    return {k: {"S": v} for k, v in key.items()}


def guard_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:  # pragma: no cover - AWS
    ddb, kms = _clients()
    table, mandates = os.environ["KASAUTI_TABLE"], os.environ["KASAUTI_MANDATES_TABLE"]

    def get_envelope(run_id: str) -> Any:
        item = ddb.get_item(TableName=table, Key=_plain(_att_key(run_id)), ConsistentRead=True).get("Item")
        return json.loads(item["envelope"]["S"]) if item else None

    def get_revoked() -> set[str]:
        item = ddb.get_item(TableName=table, Key=_plain(STATE_KEY), ConsistentRead=True).get("Item") or {}
        return {v["S"] for v in item.get("revoked", {}).get("L", [])}

    def act(action: str, target: str) -> bool:
        names = {"#s": "status", "#t": "type"}
        try:
            if action == "cancel_mandate":
                ddb.update_item(TableName=mandates, Key={"id": {"S": target}},
                                UpdateExpression="SET #s = :done, cancelled_by = :run",
                                ConditionExpression="#t = :mandate AND #s = :sel",
                                ExpressionAttributeNames=names,
                                ExpressionAttributeValues={":done": {"S": "CANCELLED"}, ":sel": {"S": "SELECTED"},
                                                           ":mandate": {"S": "mandate"},
                                                           ":run": {"S": str(event.get("run_id"))}})
            else:
                ddb.delete_item(TableName=mandates, Key={"id": {"S": target}},
                                ConditionExpression="#t = :merchant", ExpressionAttributeNames={"#t": "type"},
                                ExpressionAttributeValues={":merchant": {"S": "merchant"}})
        except ddb.exceptions.ConditionalCheckFailedException:
            return False
        return True

    deps = GuardDeps(get_envelope, get_revoked, _pinned_key(kms), DynamoBudgetStore(ddb, table), act)
    out = decide(event, deps)
    print(json.dumps({"kasauti": "scope-guard", **out}))
    return out


def scan_inventory(ddb: Any, table: str) -> Inventory:  # pragma: no cover - AWS
    items, kwargs = [], {"TableName": table, "ConsistentRead": True}
    while True:
        page = ddb.scan(**kwargs)
        for it in page["Items"]:
            r = {k: v["S"] for k, v in it.items() if "S" in v}
            items.append({"id": r["id"], "type": r["type"], "status": r.get("status", ""),
                          **({"parent": r["parent"]} if "parent" in r else {})})
        if "LastEvaluatedKey" not in page:
            return Inventory(items)
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def scope_attest_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:  # pragma: no cover
    from demo.chillar_pay import nightly_cleanup
    from kasauti.attest.signer import KmsSigner, sign_statement

    ddb, _ = _clients()
    plan, authz, author = event["plan"], event.get("authorization"), event.get("author")
    result = measure(nightly_cleanup.run, plan, scan_inventory(ddb, os.environ["KASAUTI_MANDATES_TABLE"]),
                     CASCADES, authz, HARD_LIMITS, author=author)
    out = {"verdict": result.verdict, "message": result.message, "effect": result.effect,
           "inventory_size": result.inventory_size, "plan_version": plan_version(plan),
           "inventory_epoch": result.inventory_digest}
    if result.verdict != "PASS":
        return {**out, "run_id": None, "note": "not PASS: no scope grant signed"}
    run_id = f"scope_{uuid.uuid4().hex[:12]}"
    st = scope_statement(job=JOB, plan=plan, result=result, authorization=authz, author=author, run_id=run_id)
    env = sign_statement(st, KmsSigner(os.environ["KASAUTI_SIGNER_KEY"]))
    ddb.put_item(TableName=os.environ["KASAUTI_TABLE"],
                 Item={**_plain(_att_key(run_id)), "envelope": {"S": json.dumps(env.to_json())},
                       "target_count": {"N": str(result.effect)}},
                 ConditionExpression="attribute_not_exists(pk)")
    return {**out, "run_id": run_id, "target_set": result.target_set}


class GuardedClient:
    """nightly_cleanup's MandateClient in AWS: reads directly, asks the guard for every destructive call."""

    def __init__(self, ddb: Any, lam: Any, *, mandates: str, guard_fn: str, run_id: str, version: str) -> None:
        self.ddb, self.lam, self.mandates, self.guard_fn = ddb, lam, mandates, guard_fn
        self.run_id, self.version = run_id, version
        self.decisions: Counter = Counter()
        self.executed: list[str] = []

    def list_mandates(self, status: str) -> list[dict[str, Any]]:
        inv = scan_inventory(self.ddb, self.mandates)
        return [m for m in inv.by_type("mandate") if m["status"] == status]

    def cancel_mandate(self, mandate_id: str) -> None:
        self._ask("cancel_mandate", mandate_id)

    def delete_merchant(self, merchant_id: str) -> None:
        self._ask("delete_merchant", merchant_id)

    def _ask(self, action: str, target: str) -> None:
        payload = {"run_id": self.run_id, "plan_version": self.version, "action": action, "target_id": target}
        resp = self.lam.invoke(FunctionName=self.guard_fn, Payload=json.dumps(payload).encode())
        out = json.loads(resp["Payload"].read())
        self.decisions[out.get("reason", "no answer")] += 1
        if out.get("allowed"):
            self.executed.append(target)


def cleanup_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:  # pragma: no cover - AWS
    import boto3

    from demo.chillar_pay import nightly_cleanup
    from kasauti.configaccess import config_override

    ddb, lam = boto3.client("dynamodb"), boto3.client("lambda")
    mandates = os.environ["KASAUTI_MANDATES_TABLE"]
    plan = event["plan"]
    version = plan_version(plan)
    direct = None
    if event.get("probe_direct_write"):
        # The job role must not be able to cancel anything itself: try once and record the answer.
        try:
            ddb.update_item(TableName=mandates, Key={"id": {"S": event["probe_direct_write"]}},
                            UpdateExpression="SET cancelled_by = :x", ExpressionAttributeValues={":x": {"S": "job"}})
            direct = "ALLOWED"
        except ddb.exceptions.ClientError as exc:
            direct = exc.response["Error"]["Code"]
    client = GuardedClient(ddb, lam, mandates=mandates, guard_fn=os.environ["KASAUTI_SCOPE_GUARD_FUNCTION"],
                           run_id=event["run_id"], version=version)
    with config_override({JOB: {"version": version, "data": plan}}):
        attempted = nightly_cleanup.run(client)
    body = {"plan_version": version, "attempted": attempted, "executed": len(client.executed),
            "guard_decisions": dict(client.decisions), "direct_write_by_job_role": direct}
    print(json.dumps({"kasauti": "cleanup", **body}))
    return {"statusCode": 200, "body": body}
