"""Real-time tamper alerts for the gate (§7.10, issue #38).

The reconciler polls every 5 minutes for the gate association (``gate.py``). This module
is the push side: an EventBridge rule forwards CloudTrail write events for the gate's
controls, and ``classify`` decides which ones are an alert:

  appconfig  DeleteExtensionAssociation, UpdateExtensionAssociation, DeleteExtension,
             UpdateExtension (the Stage 2 hook), UpdateDeploymentStrategy,
             DeleteDeploymentStrategy (Stage 2 refuses a redefined strategy, but someone
             tried), DeleteApplication / DeleteEnvironment / DeleteConfigurationProfile
             on the guarded app
  lambda     UpdateFunctionCode*, UpdateFunctionConfiguration*, DeleteFunction*,
             PutFunctionConcurrency*, AddPermission*, DeleteAlias* on the Enforce function
  kms        DisableKey, ScheduleKeyDeletion, PutKeyPolicy, CreateGrant, UpdateAlias on the
             signer key

IAM is a global service whose CloudTrail events reach EventBridge only in us-east-1, so
detaching the deny policy is not alerted here (see infra/README.md).

Every alert carries who did it, from where and when. Failed calls (``errorCode`` set)
are still alerts: an attempt on the gate is worth knowing about, and is labelled as such.
"""

from __future__ import annotations

import json
import os
from typing import Any

APPCONFIG_ALWAYS = {"DeleteExtensionAssociation", "UpdateExtensionAssociation", "DeleteExtension",
                    "UpdateExtension", "UpdateDeploymentStrategy", "DeleteDeploymentStrategy"}
APPCONFIG_ON_APP = {"DeleteApplication", "DeleteEnvironment", "DeleteConfigurationProfile"}
LAMBDA_PREFIXES = ("UpdateFunctionCode", "UpdateFunctionConfiguration", "DeleteFunction",
                   "PutFunctionConcurrency", "AddPermission", "DeleteAlias")
KMS_EVENTS = {"DisableKey", "ScheduleKeyDeletion", "PutKeyPolicy", "CreateGrant", "UpdateAlias"}


def _name_of(ref: str | None) -> str:
    """Function name from a name, partial ARN or full ARN (with or without a qualifier)."""
    if not ref:
        return ""
    if ref.startswith("arn:"):
        parts = ref.split(":")
        return parts[6] if len(parts) > 6 else ""
    return ref.split(":")[0]


def _key_id(ref: str | None) -> str:
    if not ref:
        return ""
    return ref.rsplit("/", 1)[-1] if ref.startswith("arn:") else ref


def classify(event: dict[str, Any], watch: dict[str, str]) -> dict[str, Any] | None:
    """An alert dict for a CloudTrail-via-EventBridge event that touches the gate, else None.

    ``watch`` keys: ``app_id``, ``enforce_function``, ``signer_key_id``.
    """
    d = event.get("detail") or {}
    if not isinstance(d, dict):
        return None
    name = str(d.get("eventName") or "")
    source = str(d.get("eventSource") or "")
    req = d.get("requestParameters") or {}
    if not isinstance(req, dict):
        req = {}
    control = None
    if source == "appconfig.amazonaws.com":
        if name in APPCONFIG_ALWAYS:
            control = "appconfig extension or deployment strategy"
        elif name in APPCONFIG_ON_APP and req.get("applicationId") == watch.get("app_id"):
            control = "guarded AppConfig application"
    elif source == "lambda.amazonaws.com":
        if name.startswith(LAMBDA_PREFIXES) and \
                _name_of(req.get("functionName")) == _name_of(watch.get("enforce_function")):
            control = "Stage 2 Enforce function"
    elif source == "kms.amazonaws.com":
        if name in KMS_EVENTS and _key_id(req.get("keyId") or req.get("targetKeyId")) == \
                _key_id(watch.get("signer_key_id")):
            control = "attestation signer key"
    if control is None:
        return None
    who = d.get("userIdentity") or {}
    return {
        "state": "GATE_TAMPER" if not d.get("errorCode") else "GATE_TAMPER_ATTEMPT",
        "control": control,
        "event": name,
        "succeeded": not d.get("errorCode"),
        "error": d.get("errorCode"),
        "who": (who.get("arn") if isinstance(who, dict) else None) or "unknown",
        "source_ip": d.get("sourceIPAddress"),
        "time": d.get("eventTime") or event.get("time"),
        "region": d.get("awsRegion") or event.get("region"),
        "request": {k: req[k] for k in sorted(req)[:8]},
        "event_id": d.get("eventID"),
    }


def watch_from_env() -> dict[str, str]:
    return {"app_id": os.environ.get("KASAUTI_WATCH_APP", ""),
            "enforce_function": os.environ.get("KASAUTI_WATCH_ENFORCE", ""),
            "signer_key_id": os.environ.get("KASAUTI_WATCH_SIGNER_KEY", "")}


def tamper_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:  # pragma: no cover - AWS
    alert = classify(event, watch_from_env())
    if alert is None:
        print(json.dumps({"kasauti": "tamper-ignored", "event": (event.get("detail") or {}).get("eventName")}))
        return {"alert": None}
    print(json.dumps({"kasauti": "ALERT", **alert}, default=str))
    topic = os.environ.get("KASAUTI_ALERT_TOPIC")
    if topic:
        import boto3

        boto3.client("sns").publish(TopicArn=topic, Subject=f"Kasauti: {alert['state']} ({alert['event']})"[:100],
                                    Message=json.dumps(alert, indent=1, default=str))
    return {"alert": alert}
