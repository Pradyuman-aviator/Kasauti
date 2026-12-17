"""AWS wiring for Stage 2 (§6.3). Thin on purpose: all decisions live in extension.py.

Environment variables (set by the SAM template):
  KASAUTI_TABLE          DynamoDB single table
  KASAUTI_PUBLIC_KEY     base64 DER of the pinned signer public key (bundled, code-signed)
  KASAUTI_ENV_POLICY     JSON {env_name: {"strategies": [...], "rollback_only": [...]}}

Items (§10.1):
  ATTSUBJ#<app>#<env>#<profile>#<sha256> / <issued_at>  -> attestation_id, envelope (JSON)
  STATE#<app>#<env>#<profile> / CURRENT                 -> policy_digest, env_name, revoked
  DEPINTENT#<app>#<env>#<profile> / <intent_id>         -> version, sha256, strategy_id, consumed
"""

from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from typing import Any

from kasauti.attest.verifier import load_public_key


@dataclass
class AwsEnforceDeps:
    table: Any
    appconfig: Any
    public_key: Any
    env_policy: dict[str, Any]

    @classmethod
    def from_env(cls) -> AwsEnforceDeps:  # pragma: no cover - AWS only
        import boto3

        return cls(
            table=boto3.resource("dynamodb").Table(os.environ["KASAUTI_TABLE"]),
            appconfig=boto3.client("appconfig"),
            public_key=load_public_key(base64.b64decode(os.environ["KASAUTI_PUBLIC_KEY"])),
            env_policy=json.loads(os.environ.get("KASAUTI_ENV_POLICY", "{}")),
        )

    def find_attestation(self, app, env, profile, sha256):
        from boto3.dynamodb.conditions import Key

        out = self.table.query(KeyConditionExpression=Key("pk").eq(f"ATTSUBJ#{app}#{env}#{profile}#{sha256}"),
                               ScanIndexForward=False, Limit=1)
        items = out.get("Items") or []
        if not items:
            return None
        return items[0]["attestation_id"], json.loads(items[0]["envelope"])

    def current_state(self, app, env, profile):
        item = self.table.get_item(Key={"pk": f"STATE#{app}#{env}#{profile}", "sk": "CURRENT"}).get("Item") or {}
        deps = self.appconfig.list_deployments(ApplicationId=app, EnvironmentId=env, MaxResults=50)["Items"]
        done = [d for d in deps if d.get("State") == "COMPLETE" and d.get("ConfigurationProfileId") == profile]
        baseline = done[0]["ConfigurationVersion"] if done else None
        return {"env_name": item.get("env_name", env), "policy_digest": item.get("policy_digest"),
                "baseline_version": int(baseline) if baseline and str(baseline).isdigit() else baseline,
                "revoked": item.get("revoked", [])}

    def consume_intent(self, app, env, profile, version, sha256, action_token=None):
        from boto3.dynamodb.conditions import Key
        from botocore.exceptions import ClientError

        pk = f"DEPINTENT#{app}#{env}#{profile}"
        for it in self.table.query(KeyConditionExpression=Key("pk").eq(pk)).get("Items", []):
            if str(it.get("version")) == str(version) and it.get("sha256") == sha256 and not it.get("consumed") \
                    and (action_token is None or it.get("action_token") == action_token):
                try:  # conditional update: exactly once
                    # "consumed" is a DynamoDB reserved word, hence the #c placeholder.
                    self.table.update_item(Key={"pk": pk, "sk": it["sk"]}, UpdateExpression="SET #c = :t",
                                           ConditionExpression="#c = :f", ExpressionAttributeNames={"#c": "consumed"},
                                           ExpressionAttributeValues={":t": True, ":f": False})
                    return {**it, "intent_id": it["sk"]}
                except ClientError as exc:
                    if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                        continue
                    raise
        return None

    def strategy_params(self, strategy_id):
        try:
            s = self.appconfig.get_deployment_strategy(DeploymentStrategyId=strategy_id)
        except Exception:  # unknown strategy or AWS error: the caller refuses
            return None
        return {k: s.get(k) for k in ("GrowthType", "GrowthFactor", "DeploymentDurationInMinutes",
                                       "FinalBakeTimeInMinutes")}

    def strategy_allowed(self, env_name, strategy_id, purpose):
        """Policy lists strategies by name or ID; AppConfig passes IDs, so resolve the name too."""
        pol = self.env_policy.get(env_name, {"strategies": [], "rollback_only": []})
        names = {strategy_id}
        try:
            names.add(self.appconfig.get_deployment_strategy(DeploymentStrategyId=strategy_id)["Name"])
        except Exception:  # predefined strategies like AppConfig.AllAtOnce are already names
            pass
        allowed = set(pol.get("strategies", [])) | (set(pol.get("rollback_only", [])) if purpose == "rollback" else set())
        return bool(names & allowed)
