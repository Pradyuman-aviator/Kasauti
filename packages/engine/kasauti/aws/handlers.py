"""Lambda entry points (§6). Each one is a thin shell over tested core logic.

- verify_handler:  Stage 1 Verify task (Step Functions). Replays the profile's
                   corpus under deployed vs candidate content, writes the verdict.
- repair_handler:  corrective repair when BLOCKED; writes options.
- attest_handler:  builds the statement, signs with KMS, indexes it for Stage 2.
- broker_handler:  Function URL (AWS_IAM): the only path to StartDeployment.
- enforce_handler: the AppConfig PRE_START_DEPLOYMENT extension (Stage 2).

The corpus here is SIMULATED demo traffic until the capture layer (#5) is
deployed; every record says so.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import uuid
from datetime import timedelta
from typing import Any

from kasauti.attest.signer import KmsSigner, sign_statement
from kasauti.attest.statement import build_statement
from kasauti.attest.verifier import load_public_key
from kasauti.broker.broker import Broker, BrokerRefusal, strategy_digest
from kasauti.compare.contract import Contract
from kasauti.enforce.extension import enforce
from kasauti.paths import CONTRACTS
from kasauti.rules.static import blocking, static_check
from kasauti.rules.structure import mine_structure
from kasauti.verify.engine import VerifyInput, verify

CONTRACT_DIR = CONTRACTS


def _profiles() -> dict[str, dict[str, Any]]:
    from demo.chillar_pay import data, price_quote, score_payment
    return {
        "risk-features": {"handler": score_payment.handler, "contract": "risk-features.yaml",
                          "request_class": data.request_class},
        "pricing": {"handler": price_quote.handler, "contract": "pricing.yaml", "request_class": data.request_class},
    }


def _deps():
    import boto3

    from kasauti.aws.adapters import AwsDeps
    kms = boto3.client("kms")
    pub = kms.get_public_key(KeyId=os.environ["KASAUTI_SIGNER_KEY"])["PublicKey"]
    return AwsDeps(table=boto3.resource("dynamodb").Table(os.environ["KASAUTI_TABLE"]),
                   appconfig=boto3.client("appconfig"), public_key=load_public_key(pub),
                   env_policy=json.loads(os.environ.get("KASAUTI_ENV_POLICY", "{}")))


def _appconfig():
    from kasauti.aws.adapters import AwsAppConfig
    return AwsAppConfig.create()


def _contract_raw(profile_name: str) -> dict[str, Any] | None:
    """The profile's contract, if one ships with the stack (static T0 limits come from it)."""
    path = CONTRACT_DIR / f"{profile_name}.yaml"
    return Contract.load(path).raw if path.exists() else None


def policy_digest(profile_name: str) -> str:
    return hashlib.sha256((CONTRACT_DIR / _profiles()[profile_name]["contract"]).read_bytes()).hexdigest()


def _configuration(event: dict[str, Any], ac: Any) -> tuple[bytes, bytes, Any, list[Any]]:
    cand = ac.get_content(event["app"], event["profile"], event["version"])
    versions = ac.deployed_versions(event["app"], event["env"], event["profile"])
    base_v = next(iter(versions), None) or event.get("baseline_version")
    base = ac.get_content(event["app"], event["profile"], base_v) if base_v else cand
    return cand, base, base_v, versions


def _inputs(event: dict[str, Any], configuration: tuple[bytes, bytes, Any, list[Any]] | None = None
            ) -> tuple[VerifyInput, bytes, Any]:
    from demo.chillar_pay import data

    cand, base, base_v, _ = configuration if configuration is not None else _configuration(event, _appconfig())
    prof = _profiles()[event["profile_name"]]
    inp = VerifyInput(handler=prof["handler"], profile=event["profile_name"], baseline=json.loads(base),
                      candidate=json.loads(cand), corpus=data.traffic(int(event.get("corpus_n", 2000))),
                      contract=Contract.load(CONTRACT_DIR / prof["contract"]),
                      change_request=event.get("change_request"), request_class=prof["request_class"],
                      baseline_version=base_v, candidate_version=event["version"])
    return inp, cand, base_v


def verify_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    ac = _appconfig()
    configuration = _configuration(event, ac)
    cand, base, base_v, versions = configuration
    risk_features = event["profile_name"] == "risk-features"
    static = static_check(event["profile_name"], cand, contract_raw=_contract_raw(event["profile_name"]))
    static_blocked = bool(blocking(static))
    if static_blocked:
        result = {
            "run_id": f"run_{uuid.uuid4().hex[:12]}",
            "stage": "pre-deploy",
            "verdict": "BLOCKED",
            "versions": {"candidate": event["version"], "baseline": base_v},
            "reasons": static,
            "coverage": {"requests": 0, "requests_by_class": {}, "label": "MEASURED"},
        }
    else:
        inp, _, _ = _inputs(event, configuration)
        findings = []
        if risk_features and len(versions) >= 2:
            history = [json.loads(base)] + [
                json.loads(ac.get_content(event["app"], event["profile"], version)) for version in versions[1:3]
            ]
            rules = mine_structure(history, variable_key_paths=frozenset({("categories",)}))
            findings = [finding for rule in rules if (finding := rule.finding(inp.candidate)) is not None]
        result = verify(inp).record
        result["notes"] = [*result.get("notes", []), *static]       # non-blocking static (T3) observations
        if findings:
            result["reasons"].extend(findings)
            if result["verdict"] == "PASS":
                result["verdict"] = "REVIEW_REQUIRED"
    record = {**result, "corpus": "SIMULATED demo traffic", "input": {k: event[k] for k in
              ("app", "env", "profile", "profile_name", "version")}}
    run_id = _deps().put_run(record)
    event = {k: v for k, v in event.items() if k not in ("review", "review_error", "explanation", "final_verdict")}
    return {**event, "engine_verdict": result["verdict"], "run_id": run_id, "verdict": result["verdict"], "baseline_version": base_v,
            "static_blocked": static_blocked, "coverage": result.get("coverage"),
            "content_sha256": hashlib.sha256(cand).hexdigest(),
            "reasons": [{k: r.get(k) for k in ("kind", "id", "field", "from", "to", "count", "requests", "effect")}
                        for r in result["reasons"]][:10]}


def repair_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    from kasauti.repair.search import repair
    inp, _, _ = _inputs(event)
    rep = repair(inp)
    return {**event, "repair": rep.to_json()}


def attest_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    if event["verdict"] != "PASS" or event.get("engine_verdict", event["verdict"]) != "PASS":
        raise ValueError("Automatic attestation requires a PASS")
    deps, ac = _deps(), _appconfig()
    cand = ac.get_content(event["app"], event["profile"], event["version"])
    strategy = event["strategy"]
    pd = policy_digest(event["profile_name"])
    deps.ensure_state(event["app"], event["env"], event["profile"], event["env_name"], pd)
    evidence = {"run": event.get("run_id"), "engine_verdict": event.get("engine_verdict", event["verdict"]),
                "final_verdict": event["verdict"]}
    st = build_statement(
        app=event["app"], profile=event["profile"], version=event["version"], content=cand,
        environment={"id": event["env"], "name": event["env_name"]}, purpose=event.get("purpose", "deploy"),
        baseline={"version": event.get("baseline_version")}, policy={"id": event["profile_name"], "digest": pd},
        verdict=event["verdict"], deployment={"strategyId": strategy, "strategyDigest": strategy_digest(ac.get_strategy(strategy))},
        requester=event.get("requester"), evidence=evidence,
        verifier={"key": os.environ["KASAUTI_SIGNER_KEY"]}, ttl=timedelta(hours=24))
    env = sign_statement(st, KmsSigner(os.environ["KASAUTI_SIGNER_KEY"]))
    sha = hashlib.sha256(cand).hexdigest()
    att_id = f"att_{event['run_id']}"
    deps.put_attestation(event["app"], event["env"], event["profile"], sha, att_id, env.to_json(),
                         st["predicate"]["timeVerified"])
    return {**event, "attestation_id": att_id}


def broker_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    body = json.loads(base64.b64decode(event["body"]) if event.get("isBase64Encoded") else event.get("body") or "{}")
    caller = (((event.get("requestContext") or {}).get("authorizer") or {}).get("iam") or {}).get("userArn", "unknown")
    ac = _appconfig()
    content = ac.get_content(body["app"], body["profile"], body["version"])
    try:
        action = Broker(_deps(), ac).deploy(app=body["app"], env=body["env"], profile=body["profile"],
                                            version=body["version"], content=content,
                                            strategy_id=body["strategy"], deployer=caller)
    except BrokerRefusal as exc:
        return {"statusCode": 403, "body": json.dumps({"refused": str(exc)})}
    return {"statusCode": 200, "body": json.dumps({"action": action.action_id, "state": action.state,
                                                   "deployment": action.deployment_number,
                                                   "history": action.history})}


def enforce_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    allowed = enforce(event, _deps())
    print(json.dumps({"kasauti": "allowed", **allowed.__dict__}))
    return {}  # never return Content
