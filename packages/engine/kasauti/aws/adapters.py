"""boto3 adapters with the same interfaces as the in-memory test doubles.

AWS facts used here are marked in the design doc: StartDeployment has no
idempotency token (hence the action token in Description), GetDeployment
returns Description and DeploymentStrategyId [verified 8 Dec].
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from typing import Any

from kasauti.enforce.aws_deps import AwsEnforceDeps


@dataclass
class AwsAppConfig:
    client: Any

    @classmethod
    def create(cls) -> AwsAppConfig:  # pragma: no cover
        import boto3
        return cls(boto3.client("appconfig"))

    def get_strategy(self, strategy_id: str) -> dict[str, Any]:
        s = self.client.get_deployment_strategy(DeploymentStrategyId=strategy_id)
        return {k: s.get(k) for k in ("GrowthType", "GrowthFactor", "DeploymentDurationInMinutes",
                                       "FinalBakeTimeInMinutes")}

    def get_content(self, app: str, profile: str, version: Any) -> bytes:
        out = self.client.get_hosted_configuration_version(ApplicationId=app, ConfigurationProfileId=profile,
                                                           VersionNumber=int(version))
        return out["Content"].read()

    def list_deployments(self, app: str, env: str) -> list[dict[str, Any]]:
        items = self.client.list_deployments(ApplicationId=app, EnvironmentId=env, MaxResults=50)["Items"]
        return [{"DeploymentNumber": d["DeploymentNumber"], "State": d.get("State"),
                 "ConfigurationVersion": d.get("ConfigurationVersion"),
                 "ConfigurationProfileId": d.get("ConfigurationProfileId")} for d in items]

    def latest_deployment_number(self, app: str, env: str) -> int:
        nums = [d["DeploymentNumber"] for d in self.list_deployments(app, env)]
        return max(nums) if nums else 0

    def deployed_versions(self, app: str, env: str, profile: str) -> list[Any]:
        done = [d for d in self.list_deployments(app, env)
                if d["State"] == "COMPLETE" and d["ConfigurationProfileId"] == profile]
        return list(dict.fromkeys(
            d["ConfigurationVersion"] for d in sorted(done, key=lambda d: d["DeploymentNumber"], reverse=True)
        ))

    def deployed_version(self, app: str, env: str, profile: str) -> Any:
        return next(iter(self.deployed_versions(app, env, profile)), None)

    def get_deployment(self, app: str, env: str, number: int) -> dict[str, Any]:
        return self.client.get_deployment(ApplicationId=app, EnvironmentId=env, DeploymentNumber=number)

    def start_deployment(self, *, app: str, env: str, profile: str, version: Any, strategy: str,
                         description: str, latest_deployment_number: int | None = None) -> int:
        kw: dict[str, Any] = dict(ApplicationId=app, EnvironmentId=env, ConfigurationProfileId=profile,
                                  ConfigurationVersion=str(version), DeploymentStrategyId=strategy,
                                  Description=description[:1024])
        # Conflicting-update guard: the design doc relies on LatestDeploymentNumber; confirm the
        # exact parameter in the #1 sandbox tests before passing it. Until then the broker's
        # environment lock and reconciliation by action token prevent duplicates.
        _ = latest_deployment_number
        return self.client.start_deployment(**kw)["DeploymentNumber"]


@dataclass
class AwsDeps(AwsEnforceDeps):
    """Stage 2 deps plus what the broker and attest steps write."""

    lease_seconds: int = 600

    def acquire_lock(self, app: str, env: str) -> int | None:
        from botocore.exceptions import ClientError
        now = int(time.time())
        token = int(time.time() * 1000)
        try:
            self.table.put_item(
                Item={"pk": f"LOCK#{app}#{env}", "sk": "LOCK", "owner": "broker", "fence": token,
                      "expires": now + self.lease_seconds},
                ConditionExpression="attribute_not_exists(pk) OR expires < :now",
                ExpressionAttributeValues={":now": now})
            return token
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return None
            raise

    def release_lock(self, app: str, env: str) -> None:
        self.table.delete_item(Key={"pk": f"LOCK#{app}#{env}", "sk": "LOCK"})

    def put_intent(self, intent: dict[str, Any]) -> None:
        item = {**intent, "pk": f"DEPINTENT#{intent['app']}#{intent['env']}#{intent['profile']}",
                "sk": intent["intent_id"], "version": str(intent["version"])}
        self.table.put_item(Item=item, ConditionExpression="attribute_not_exists(pk)")

    def put_attestation(self, app: str, env: str, profile: str, sha256: str, att_id: str,
                        envelope: dict[str, Any], issued_at: str) -> None:
        self.table.put_item(Item={"pk": f"ATTSUBJ#{app}#{env}#{profile}#{sha256}", "sk": issued_at,
                                  "attestation_id": att_id, "envelope": json.dumps(envelope)})

    def ensure_state(self, app: str, env: str, profile: str, env_name: str, policy_digest: str) -> None:
        self.table.put_item(Item={"pk": f"STATE#{app}#{env}#{profile}", "sk": "CURRENT", "env_name": env_name,
                                  "policy_digest": policy_digest, "revoked": []})

    def put_run(self, run: dict[str, Any]) -> str:
        run_id = run.get("run_id") or f"run_{uuid.uuid4().hex[:12]}"
        encoded = json.dumps(run, default=str)
        if len(encoded) > 350_000:
            # Keep a parseable, explicitly partial record instead of slicing through JSON.
            from kasauti.explain.llm import projection
            encoded = json.dumps({**projection(run), "run_id": run_id, "partial": True})
        self.table.put_item(Item={"pk": f"RUN#{run_id}", "sk": "META", "verdict": run.get("verdict"),
                                  "record": encoded})
        return run_id
