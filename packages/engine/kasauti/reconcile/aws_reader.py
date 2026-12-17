"""Read the four states from AWS and run the reconciler on a schedule (§7.10).

Thin on purpose: every decision is in ``states.py``. The reader uses string
key expressions so it works with a boto3 DynamoDB ``Table`` resource and with
the in-memory fakes in the tests.

Sources:

- DESIRED    ``DEPINTENT#<app>#<env>#<profile>`` items written by the broker. The
             latest intent wins (``requested_at`` when present, else the highest version).
- VALIDATED  ``ATTSUBJ#<app>#<env>#<profile>#<sha256>`` items. The pk carries the content
             digest, so this is a Scan with ``begins_with(pk, ...)``. An attestation counts
             when its signature verifies (if a public key is configured), it is not revoked
             (``STATE#...`` item), its environment id matches and its verdict allows deployment
             (PASS, or REVIEW_REQUIRED with an approver other than the requester). Expiry is
             not checked: an attestation that expired after its deployment still validated it.
- DEPLOYED   AppConfig ``ListDeployments``: COMPLETE deployments of this profile.
- SERVED     ``SERVED#<app>#<env>#<profile>`` items, one per consumer and time window,
             written by the consumers' served-version telemetry (format below).

Served-version telemetry item (defined here; written by consumers or a log subscription):

    pk  SERVED#<app>#<env>#<profile>
    sk  <window_end epoch seconds, 12 digits>#<function>#<function_version>#<request_class or ->
    function, function_version, profile, version (string), count (number),
    window_end (number, epoch seconds), request_class (optional string)

Each run writes ``RECON#<app>#<env>#<profile> / <iso time>`` with the mismatches and
the LPG decision, and publishes alerts to SNS when ``KASAUTI_ALERT_TOPIC`` is set.

Environment variables for ``reconcile_handler``:
  KASAUTI_TABLE              DynamoDB single table (required)
  KASAUTI_RECONCILE_TARGETS  JSON list of {app, env, profile, cache_ttl_s?, poll_interval_s?,
                             classes?, since?} when the event carries no "targets"
  KASAUTI_SIGNER_KEY         KMS key id; its public key verifies attestation signatures (optional)
  KASAUTI_ALERT_TOPIC        SNS topic ARN for alerts (optional)
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from kasauti.attest.dsse import Envelope
from kasauti.attest.verifier import Refused, verify_signature
from kasauti.reconcile.states import (
    DEFAULT_POLL_INTERVAL_S,
    Deployment,
    ServedRecord,
    current_deployment,
    lpg_eligible,
    reconcile,
)

ALLOWING_VERDICTS = ("PASS", "REVIEW_REQUIRED")


@dataclass
class Target:
    app: str
    env: str
    profile: str
    cache_ttl_s: float = 0
    poll_interval_s: float = DEFAULT_POLL_INTERVAL_S
    classes: list[str] | None = None
    since: float | None = None

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> Target:
        return cls(app=d["app"], env=d["env"], profile=d["profile"], cache_ttl_s=float(d.get("cache_ttl_s", 0)),
                   poll_interval_s=float(d.get("poll_interval_s", DEFAULT_POLL_INTERVAL_S)),
                   classes=d.get("classes"), since=d.get("since"))


def served_item(app: str, env: str, r: ServedRecord) -> dict[str, Any]:
    """The DynamoDB item for one served-version telemetry record."""
    sk = f"{int(r.window_end):012d}#{r.function}#{r.function_version}#{r.request_class or '-'}"
    item = {"pk": f"SERVED#{app}#{env}#{r.profile}", "sk": sk,
            "function": r.function, "function_version": str(r.function_version), "profile": r.profile,
            "version": str(r.version), "count": int(r.count), "window_end": int(r.window_end)}
    if r.request_class:
        item["request_class"] = r.request_class
    return item


def _epoch(t: Any) -> float | None:
    if t is None:
        return None
    if isinstance(t, datetime):
        return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()
    if isinstance(t, str):
        return datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp()
    return float(t)


def _vnum(v: Any) -> tuple[int, Any]:
    s = str(v)
    return (1, int(s)) if s.isdigit() else (0, s)


@dataclass
class AwsStateReader:
    table: Any                      # boto3 DynamoDB Table (or a fake with query/scan/get_item)
    appconfig: Any                  # boto3 appconfig client (or a fake with list_deployments)
    public_key: Any = None          # verifies attestation signatures when set
    served_lookback_s: float = 6 * 3600

    @classmethod
    def from_env(cls) -> AwsStateReader:  # pragma: no cover - AWS only
        import boto3

        from kasauti.attest.verifier import load_public_key
        key = None
        if os.environ.get("KASAUTI_SIGNER_KEY"):
            pub = boto3.client("kms").get_public_key(KeyId=os.environ["KASAUTI_SIGNER_KEY"])["PublicKey"]
            key = load_public_key(pub)
        return cls(boto3.resource("dynamodb").Table(os.environ["KASAUTI_TABLE"]), boto3.client("appconfig"), key)

    # ---- DynamoDB paging helpers --------------------------------------------
    def _query(self, **kw: Any) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        while True:
            out = self.table.query(**kw)
            items += out.get("Items") or []
            if not out.get("LastEvaluatedKey"):
                return items
            kw["ExclusiveStartKey"] = out["LastEvaluatedKey"]

    def _scan(self, **kw: Any) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        while True:
            out = self.table.scan(**kw)
            items += out.get("Items") or []
            if not out.get("LastEvaluatedKey"):
                return items
            kw["ExclusiveStartKey"] = out["LastEvaluatedKey"]

    # ---- the four states ------------------------------------------------------
    def desired(self, app: str, env: str, profile: str) -> Any:
        items = self._query(KeyConditionExpression="pk = :pk",
                            ExpressionAttributeValues={":pk": f"DEPINTENT#{app}#{env}#{profile}"})
        if not items:
            return None
        latest = max(items, key=lambda it: (_epoch(it.get("requested_at")) or 0, _vnum(it.get("version"))))
        return str(latest["version"])

    def validated(self, app: str, env: str, profile: str) -> set[str]:
        state = self.table.get_item(Key={"pk": f"STATE#{app}#{env}#{profile}", "sk": "CURRENT"}).get("Item") or {}
        revoked = set(state.get("revoked") or [])
        items = self._scan(FilterExpression="begins_with(pk, :p)",
                           ExpressionAttributeValues={":p": f"ATTSUBJ#{app}#{env}#{profile}#"})
        out: set[str] = set()
        prefix = f"appconfig://{app}/{profile}/"
        for it in items:
            if it.get("attestation_id") in revoked:
                continue
            try:
                env_ = Envelope.from_json(json.loads(it["envelope"]))
                st = verify_signature(env_, self.public_key) if self.public_key is not None else env_.statement()
            except (Refused, KeyError, ValueError):
                continue
            p = st.get("predicate") or {}
            if (p.get("environment") or {}).get("id") != env or p.get("verificationResult") not in ALLOWING_VERDICTS:
                continue
            if p["verificationResult"] == "REVIEW_REQUIRED" and not any(
                    a.get("approver") and a.get("approver") != p.get("requester") for a in p.get("approvals") or []):
                continue
            name = ((st.get("subject") or [{}])[0]).get("name", "")
            if name.startswith(prefix):
                out.add(name[len(prefix):])
        return out

    def deployed(self, app: str, env: str, profile: str) -> list[Deployment]:
        items: list[dict[str, Any]] = []
        kw: dict[str, Any] = {"ApplicationId": app, "EnvironmentId": env, "MaxResults": 50}
        while True:
            out = self.appconfig.list_deployments(**kw)
            items += out.get("Items") or []
            if not out.get("NextToken"):
                break
            kw["NextToken"] = out["NextToken"]
        deps = []
        for d in items:
            if d.get("State") != "COMPLETE" or d.get("ConfigurationProfileId") != profile:
                continue
            at = _epoch(d.get("CompletedAt")) or _epoch(d.get("StartedAt")) or 0.0
            deps.append(Deployment(str(d["ConfigurationVersion"]), at, int(d["DeploymentNumber"])))
        return deps

    def served(self, app: str, env: str, profile: str, since: float) -> list[ServedRecord]:
        items = self._query(KeyConditionExpression="pk = :pk AND sk >= :from",
                            ExpressionAttributeValues={":pk": f"SERVED#{app}#{env}#{profile}",
                                                       ":from": f"{int(since):012d}"})
        return [ServedRecord(it["function"], str(it.get("function_version", "")), it.get("profile", profile),
                             str(it["version"]), int(it["count"]), float(it["window_end"]), it.get("request_class"))
                for it in items]


@dataclass
class ReconcileRun:
    reader: AwsStateReader
    publish: Callable[[str, str], None] | None = None     # (subject, message) -> SNS
    write: bool = True
    results: list[dict[str, Any]] = field(default_factory=list)

    def one(self, t: Target, now: float) -> dict[str, Any]:
        r = self.reader
        desired = r.desired(t.app, t.env, t.profile)
        validated = r.validated(t.app, t.env, t.profile)
        deployed = r.deployed(t.app, t.env, t.profile)
        served = r.served(t.app, t.env, t.profile, now - r.served_lookback_s)
        ms = reconcile(desired, validated, deployed, served, now, t.poll_interval_s, t.cache_ttl_s,
                       since=t.since, lpg_classes=t.classes)
        cur = current_deployment(deployed)
        lpg = (lpg_eligible(cur.version, cur.completed_at, served, now, t.poll_interval_s, t.cache_ttl_s,
                            classes=t.classes).to_json() if cur else None)
        attested_current = cur is not None and str(cur.version) in validated
        result = {"app": t.app, "env": t.env, "profile": t.profile,
                  "at": datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "states": {"desired": desired, "validated": sorted(validated, key=_vnum),
                             "deployed": cur.version if cur else None,
                             "served": sorted({s.version for s in served}, key=_vnum)},
                  "mismatches": [m.to_json() for m in ms], "alerts": sum(m.is_alert for m in ms),
                  "lpg": lpg, "lpg_eligible": bool(lpg and lpg["eligible"] and attested_current)}
        if self.write:
            r.table.put_item(Item={"pk": f"RECON#{t.app}#{t.env}#{t.profile}", "sk": result["at"],
                                   "alerts": result["alerts"], "lpg_eligible": result["lpg_eligible"],
                                   "record": json.dumps(result, default=str)[:350_000]})
        if self.publish and result["alerts"]:
            text = "\n".join(m.message for m in ms if m.is_alert)
            self.publish(f"Kasauti reconciler: {result['alerts']} alert(s) for {t.app}/{t.env}/{t.profile}"[:100],
                         text)
        self.results.append(result)
        return result


def run_reconcile(targets: list[Target], reader: AwsStateReader, now: float | None = None,
                  publish: Callable[[str, str], None] | None = None, write: bool = True) -> dict[str, Any]:
    run = ReconcileRun(reader, publish, write)
    now = time.time() if now is None else now
    for t in targets:
        run.one(t, now)
    return {"results": run.results, "alerts": sum(r["alerts"] for r in run.results)}


def reconcile_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:  # pragma: no cover - AWS
    """Scheduled (EventBridge, every 5 min). Reads the four states and reports mismatches."""
    raw = (event or {}).get("targets") or json.loads(os.environ.get("KASAUTI_RECONCILE_TARGETS", "[]"))
    publish = None
    if os.environ.get("KASAUTI_ALERT_TOPIC"):
        import boto3
        sns = boto3.client("sns")

        def publish(subject: str, message: str) -> None:
            sns.publish(TopicArn=os.environ["KASAUTI_ALERT_TOPIC"], Subject=subject, Message=message)
    out = run_reconcile([Target.from_json(t) for t in raw], AwsStateReader.from_env(), publish=publish)
    if os.environ.get("KASAUTI_GATE_APP_ARN") and os.environ.get("KASAUTI_GATE_EXTENSION"):
        import boto3

        from kasauti.reconcile.gate import check_gate
        gate = check_gate(boto3.client("appconfig"), os.environ["KASAUTI_GATE_APP_ARN"],
                          os.environ["KASAUTI_GATE_EXTENSION"])
        out["gate"] = gate or {"state": "GATE_PRESENT"}
        if gate:
            out["alerts"] += 1
            print(json.dumps({"kasauti": "ALERT", **gate}))
            if publish:
                publish("Kasauti: GATE_REMOVED", json.dumps(gate))
    print(json.dumps({"kasauti": "reconcile", "alerts": out["alerts"], "gate": out.get("gate"),
                      "targets": [{k: r[k] for k in ("app", "env", "profile", "alerts", "lpg_eligible")}
                                  for r in out["results"]]}))
    return out
