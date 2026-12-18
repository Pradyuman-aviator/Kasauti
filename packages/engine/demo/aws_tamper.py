"""Prove the real-time tamper alert in AWS (#38) and write the evidence.

    AWS_PROFILE=kasauti python -m demo.aws_tamper

Never touches the real gate. It creates a throwaway AppConfig application, attaches the
AWS-owned extension AWS.AppConfig.DeploymentNotificationsToEventBridge to it, then calls
DeleteExtensionAssociation, the same API that would remove Kasauti's Stage 2 hook.
CloudTrail delivers the call to EventBridge, the TamperAlertFunction classifies it and
publishes to the alert topic. The script polls the function's log for the ALERT line that
names this association, measures the delay, cleans up, and writes
docs/aws-evidence/tamper-alert-<timestamp>.json (account ID masked). MEASURED.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from typing import Any

import boto3

from kasauti.paths import EVIDENCE

STACK = "kasauti"
EXTENSION = "AWS.AppConfig.DeploymentNotificationsToEventBridge"
TIMEOUT_S = 900


def _mask(text: str, account: str) -> str:
    text = re.sub(account, "<account-id>", text)
    return re.sub(r'"source_ip": "[^"]*"', '"source_ip": "<masked>"', text)


def main() -> int:
    cfn, appconfig, logs = boto3.client("cloudformation"), boto3.client("appconfig"), boto3.client("logs")
    account = boto3.client("sts").get_caller_identity()["Account"]
    outs = {o["OutputKey"]: o["OutputValue"] for o in cfn.describe_stacks(StackName=STACK)["Stacks"][0]["Outputs"]}
    fn = outs["TamperAlertFunctionName"]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    app = appconfig.create_application(Name=f"kasauti-tamper-test-{stamp}",
                                       Description="Throwaway app for the tamper-alert test; safe to delete")
    app_arn = f"arn:aws:appconfig:{boto3.session.Session().region_name}:{account}:application/{app['Id']}"
    out: dict[str, Any] = {"label": "MEASURED", "test_app": app["Id"], "extension": EXTENSION, "function": fn}
    try:
        assoc = appconfig.create_extension_association(ExtensionIdentifier=EXTENSION, ResourceIdentifier=app_arn)
        out["association"] = assoc["Id"]
        t0 = time.time()
        appconfig.delete_extension_association(ExtensionAssociationId=assoc["Id"])
        out["deleted_at"] = datetime.fromtimestamp(t0, timezone.utc).isoformat(timespec="seconds")
        print(f"deleted association {assoc['Id']} at {out['deleted_at']}; waiting for the alert (up to {TIMEOUT_S} s)")
        alert = None
        while time.time() - t0 < TIMEOUT_S and alert is None:
            time.sleep(15)
            try:
                evs = logs.filter_log_events(logGroupName=f"/aws/lambda/{fn}", startTime=int((t0 - 60) * 1000),
                                             filterPattern=f'"ALERT" "{assoc["Id"]}"')["events"]
            except logs.exceptions.ResourceNotFoundException:
                continue  # log group appears on the first invocation
            for e in evs:
                body = e["message"][e["message"].find("{"):]
                alert = {"log_time": datetime.fromtimestamp(e["timestamp"] / 1000, timezone.utc).isoformat(
                    timespec="seconds"), "delay_s": round(e["timestamp"] / 1000 - t0, 1), "alert": json.loads(body)}
                break
            print(f"  {time.time() - t0:.0f} s: {'ALERT seen' if alert else 'not yet'}")
        out["result"] = "ALERTED" if alert else f"NO ALERT within {TIMEOUT_S} s"
        out["alert"] = alert
    finally:
        appconfig.delete_application(ApplicationId=app["Id"])
        out["cleanup"] = "test application deleted"
    text = _mask(json.dumps(out, indent=1, default=str), account)
    path = EVIDENCE / f"tamper-alert-{stamp}.json"
    path.write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"wrote {path}")
    return 0 if out["result"] == "ALERTED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
