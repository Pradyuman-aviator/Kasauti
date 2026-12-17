"""The flagship story against real AWS (SIMULATED traffic, real AppConfig/KMS/Step Functions).

    AWS_PROFILE=kasauti python -m demo.aws_flow

1. Bootstrap: publish risk-features v42 as a hosted version, verify, attest, deploy via the broker.
2. Publish v43 (the generator's refresh): Stage 1 BLOCKS it and offers repairs.
3. Publish the repaired v43 (153 of 154 edits): PASS -> attested -> deployed through the broker.
4. Publish a tampered copy and call StartDeployment directly: Stage 2 refuses it.
5. Ask the broker for AllAtOnce on the attested repair: refused.
Evidence (execution ARNs, deployment numbers, refusal messages) goes to docs/aws-evidence/run-<ts>.json.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import boto3

from demo.chillar_pay import data
from demo.gate_world import repaired_v43
from kasauti.aws import cli_aws

OUT = Path(__file__).resolve().parents[1] / "docs" / "aws-evidence"


def publish(ac, app: str, profile: str, cfg: dict[str, Any], note: str) -> int:
    out = ac.create_hosted_configuration_version(ApplicationId=app, ConfigurationProfileId=profile,
                                                 Content=json.dumps(cfg, sort_keys=True).encode(),
                                                 ContentType="application/json", Description=note[:1024])
    return int(out["VersionNumber"])


def wait_deployment(ac, app: str, env: str, number: int, timeout: int = 900) -> str:
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = ac.get_deployment(ApplicationId=app, EnvironmentId=env, DeploymentNumber=number)["State"]
        if st in ("COMPLETE", "ROLLED_BACK", "REVERTED"):
            return st
        time.sleep(10)
    return "TIMEOUT"


def main() -> dict[str, Any]:
    o = cli_aws.stack_outputs()
    ac = boto3.client("appconfig")
    app, prod, prof = o["ApplicationId"], o["ProdEnvironmentId"], o["RiskFeaturesProfileId"]
    ev: dict[str, Any] = {"stack": o, "steps": []}

    def step(name: str, result: Any) -> Any:
        print(f"\n== {name}\n{json.dumps(result, indent=2, default=str)[:1500]}")
        ev["steps"].append({"step": name, "result": result})
        return result

    v42 = data.risk_features_v42()
    from kasauti.aws.adapters import AwsAppConfig
    already = AwsAppConfig(ac).deployed_version(app, prod, prof)
    if already:   # a gated baseline is already live: skip the bootstrap rollout
        step("baseline already deployed", f"v{already}")
        return _rest(ac, o, app, prod, prof, v42, ev, step)
    n42 = publish(ac, app, prof, v42, "v42 baseline (SIMULATED demo config)")
    step(f"verify v{n42} (bootstrap baseline)", cli_aws.verify("prod", "risk-features", n42, None))
    d = step(f"deploy v{n42} through the broker", cli_aws.deploy("prod", "risk-features", n42, None))
    num = (d.get("body") or {}).get("deployment")
    if num:
        step(f"deployment {num} state", wait_deployment(ac, app, prod, num))

    return _rest(ac, o, app, prod, prof, v42, ev, step)


def _rest(ac, o, app, prod, prof, v42, ev, step) -> dict[str, Any]:
    n43 = publish(ac, app, prof, data.risk_features_v43(v42), "v43 daily refresh by the generator (154 edits)")
    step(f"verify v{n43} (generator refresh)", cli_aws.verify("prod", "risk-features", n43, None))

    n43r = publish(ac, app, prof, repaired_v43(), "v43 repaired: fallback edit reverted (153 of 154)")
    step(f"verify v{n43r} (repair option 1)", cli_aws.verify("prod", "risk-features", n43r, None))
    d = step(f"deploy v{n43r} through the broker", cli_aws.deploy("prod", "risk-features", n43r, None))
    num = (d.get("body") or {}).get("deployment")
    if num:
        step(f"deployment {num} state", wait_deployment(ac, app, prod, num))

    tampered = repaired_v43()
    tampered["categories"]["5411"]["decline_threshold"] = 0.99
    n44 = publish(ac, app, prof, tampered, "v44: one field changed after signing (tamper test)")
    try:
        ac.start_deployment(ApplicationId=app, EnvironmentId=prod, ConfigurationProfileId=prof,
                            ConfigurationVersion=str(n44), DeploymentStrategyId=o["Linear20StrategyId"],
                            Description="direct deploy, bypassing the broker")
        step("direct StartDeployment of tampered v44", "ALLOWED (unexpected)")
    except Exception as exc:  # Stage 2 refusal surfaces here
        step("direct StartDeployment of tampered v44", f"REFUSED: {type(exc).__name__}: {exc}")

    step(f"broker: v{n43r} with AllAtOnce", cli_aws.deploy("prod", "risk-features", n43r, "AppConfig.AllAtOnce"))

    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"run-{time.strftime('%Y%m%d-%H%M%S')}.json"
    acct = boto3.client("sts").get_caller_identity()["Account"]
    text = json.dumps(ev, indent=2, default=str).replace(acct, "<account-id>")   # public repo: mask the account
    path.write_text(text, encoding="utf-8")
    print(f"\nevidence written to {path}")
    return ev


if __name__ == "__main__":
    main()
