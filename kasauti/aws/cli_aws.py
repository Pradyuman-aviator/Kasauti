"""AWS commands for the `kasauti` CLI (#17): verify (Stage 1) and deploy (broker)."""

from __future__ import annotations

import json
import time
from typing import Any


def stack_outputs(stack: str = "kasauti") -> dict[str, str]:
    import boto3
    outs = boto3.client("cloudformation").describe_stacks(StackName=stack)["Stacks"][0].get("Outputs", [])
    return {o["OutputKey"]: o["OutputValue"] for o in outs}


def verify(env_name: str, profile_name: str, version: int, strategy: str | None, stack: str = "kasauti",
           wait: bool = True) -> dict[str, Any]:
    import boto3
    o = stack_outputs(stack)
    env_id = o["ProdEnvironmentId"] if env_name == "prod" else o["StagingEnvironmentId"]
    profile_id = o["RiskFeaturesProfileId"] if profile_name == "risk-features" else profile_name
    payload = {"app": o["ApplicationId"], "env": env_id, "env_name": env_name, "profile": profile_id,
               "profile_name": profile_name, "version": version, "strategy": strategy or o["Linear20StrategyId"],
               "requester": boto3.client("sts").get_caller_identity()["Arn"]}
    sfn = boto3.client("stepfunctions")
    ex = sfn.start_execution(stateMachineArn=o["VerifyStateMachineArn"], input=json.dumps(payload))
    if not wait:
        return {"execution": ex["executionArn"]}
    while True:
        d = sfn.describe_execution(executionArn=ex["executionArn"])
        if d["status"] != "RUNNING":
            return {"status": d["status"], "output": json.loads(d.get("output") or "{}"),
                    "execution": ex["executionArn"]}
        time.sleep(3)


def deploy(env_name: str, profile_name: str, version: int, strategy: str | None, stack: str = "kasauti") -> dict[str, Any]:
    import boto3
    import urllib3
    from botocore.auth import SigV4Auth
    from botocore.awsrequest import AWSRequest

    o = stack_outputs(stack)
    env_id = o["ProdEnvironmentId"] if env_name == "prod" else o["StagingEnvironmentId"]
    profile_id = o["RiskFeaturesProfileId"] if profile_name == "risk-features" else profile_name
    body = json.dumps({"app": o["ApplicationId"], "env": env_id, "profile": profile_id, "version": version,
                       "strategy": strategy or o["Linear20StrategyId"]})
    session = boto3.Session()
    req = AWSRequest(method="POST", url=o["BrokerUrl"], data=body, headers={"Content-Type": "application/json"})
    SigV4Auth(session.get_credentials(), "lambda", session.region_name).add_auth(req)
    resp = urllib3.PoolManager().request("POST", o["BrokerUrl"], body=body, headers=dict(req.headers))
    return {"status": resp.status, "body": json.loads(resp.data or b"{}")}
