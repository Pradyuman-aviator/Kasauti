"""Emit deterministic Chillar Pay configuration and synthetic traffic."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from demo.chillar_pay import data


def nonnegative_count(value: str) -> int:
    count = int(value)
    if count < 0:
        raise argparse.ArgumentTypeError("count must be nonnegative")
    return count


def invoke_live(client: Any, function: str, event: dict[str, Any], *, check_score: bool = False) -> str:
    response = client.invoke(
        FunctionName=function,
        Qualifier="live",
        InvocationType="RequestResponse",
        Payload=json.dumps(event).encode(),
    )
    with response["Payload"] as payload:
        if response.get("FunctionError"):
            raise RuntimeError(f"Lambda reported {response['FunctionError']} for {event['payment_id']}")
        try:
            result = json.load(payload)
        except (UnicodeError, json.JSONDecodeError) as error:
            raise RuntimeError(f"Invalid Lambda response for {event['payment_id']}") from error
    if not isinstance(result, dict) or result.get("statusCode") != 200:
        raise RuntimeError(f"Unexpected Lambda response for {event['payment_id']}")
    if check_score:
        body = result.get("body")
        if not isinstance(body, dict) or body.get("decision") not in ("DECLINE", "STEP_UP", "APPROVE"):
            raise RuntimeError(f"Missing scoring decision for {event['payment_id']}")
    version = response.get("ExecutedVersion")
    if not isinstance(version, str) or not version.isascii() or not version.isdecimal():
        raise RuntimeError(f"Missing numbered Lambda version for {event['payment_id']}")
    return version


def aws_client(parser: argparse.ArgumentParser, service: str) -> Any:
    try:
        import boto3
    except ImportError:
        parser.error("AWS commands require the 'aws' extra")
    return boto3.client(service)


def weighted_live_versions(client: Any, function: str) -> set[str]:
    alias = client.get_alias(FunctionName=function, Name="live")
    primary = alias["FunctionVersion"]
    weights = alias.get("RoutingConfig", {}).get("AdditionalVersionWeights", {})
    if len(weights) == 1:
        secondary, weight = next(iter(weights.items()))
        if primary != secondary and 0 < weight < 1:
            return {primary, secondary}
    raise RuntimeError("The live alias must route traffic to two published versions")


def check_hosted_candidate(client: Any, outputs: dict[str, str], number: int) -> dict[str, Any]:
    """Read back the actual uploaded document, independent of the hosted version number."""
    from kasauti.diff.units import diff

    result = client.get_hosted_configuration_version(
        ApplicationId=outputs["ApplicationId"],
        ConfigurationProfileId=outputs["RiskFeaturesProfileId"],
        VersionNumber=number,
    )
    with result["Content"] as stream:
        raw = stream.read()
    candidate = json.loads(raw)
    if result["VersionNumber"] != number or candidate != data.risk_features_v43():
        raise RuntimeError("Hosted risk-features content does not match the generated v43 candidate")
    edits = len(diff(data.risk_features_v42(), candidate))
    if edits != 154:
        raise RuntimeError("Expected exactly 154 changed paths from the simulated v42 baseline")
    return {
        "hosted_version": {"value": number, "kind": "MEASURED"},
        "candidate": "SIMULATED risk-features v43",
        "content_sha256": hashlib.sha256(raw).hexdigest(),
        "changed_paths": {"value": edits, "kind": "MEASURED"},
    }


def main(
    argv: list[str] | None = None,
    *,
    lambda_client: Any = None,
    appconfig_client: Any = None,
    stack_client: Any = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    config_parser = commands.add_parser("config", help="emit a risk-features JSON document")
    config_parser.add_argument("--version", type=int, choices=(42, 43), default=43)
    traffic_parser = commands.add_parser("traffic", help="emit synthetic requests as JSON lines")
    traffic_parser.add_argument("--count", type=nonnegative_count, default=2000)
    traffic_parser.add_argument("--seed", type=int, default=42)
    traffic_parser.add_argument("--function", help="invoke this scoring Lambda's live alias")
    traffic_parser.add_argument(
        "--verify-routing", action="store_true", help="require successful traffic through both configured versions"
    )
    publish_parser = commands.add_parser("publish-v43", help="create a hosted AppConfig version")
    publish_parser.add_argument("--application-id", required=True)
    publish_parser.add_argument("--profile-id", required=True)
    publish_parser.add_argument("--latest-version-number", type=int)
    check = commands.add_parser("check-aws", help="check a hosted v43 candidate and the staging scoring alias")
    check.add_argument("--stack", required=True)
    check.add_argument("--hosted-version", type=int, required=True)
    check.add_argument("--count", type=nonnegative_count, default=20)
    check.add_argument("--seed", type=int, default=42)
    check.set_defaults(verify_routing=True)
    args = parser.parse_args(argv)
    evidence: dict[str, Any] = {}
    if args.command == "check-aws":
        if args.count < 2 or args.hosted_version < 1:
            check.error("provide a positive hosted version and at least two requests")
        if stack_client is None:
            stack_client = aws_client(parser, "cloudformation")
        stack = stack_client.describe_stacks(StackName=args.stack)["Stacks"][0]
        outputs = {row["OutputKey"]: row["OutputValue"] for row in stack.get("Outputs", [])}
        required = {"ScoringFunctionName", "ScoringPublishedVersion", "ApplicationId", "RiskFeaturesProfileId"}
        if missing := required - outputs.keys():
            check.error("missing stack outputs: " + ", ".join(sorted(missing)))
        args.function = outputs["ScoringFunctionName"]
        if appconfig_client is None:
            appconfig_client = aws_client(parser, "appconfig")
        evidence = check_hosted_candidate(appconfig_client, outputs, args.hosted_version)
    if args.command == "traffic" and args.verify_routing and (not args.function or args.count < 2):
        traffic_parser.error("--verify-routing requires --function and at least two requests")

    if args.command == "config":
        config = data.risk_features_v42() if args.version == 42 else data.risk_features_v43()
        print(json.dumps(config))
    elif args.command == "publish-v43":
        from demo.chillar_pay.publish import publish_v43

        if appconfig_client is None:
            appconfig_client = aws_client(parser, "appconfig")
        result = publish_v43(
            appconfig_client,
            application_id=args.application_id,
            profile_id=args.profile_id,
            latest_version_number=args.latest_version_number,
        )
        print(json.dumps({"hosted_version": {"value": result["VersionNumber"], "kind": "MEASURED"}}))
    elif not args.function:
        for event in data.traffic(args.count, args.seed):
            print(json.dumps(event))
    else:
        if args.count and lambda_client is None:
            lambda_client = aws_client(parser, "lambda")
        expected_versions = weighted_live_versions(lambda_client, args.function) if args.verify_routing else None
        if args.command == "check-aws":
            if not expected_versions or outputs["ScoringPublishedVersion"] not in expected_versions:
                check.error("live alias does not include the current stack scoring version")
            evidence["alias"] = "live"
            evidence["configured_versions"] = {"value": sorted(expected_versions), "kind": "MEASURED"}
        versions: Counter[str] = Counter()
        for event in data.traffic(args.count, args.seed):
            version = invoke_live(lambda_client, args.function, event, check_score=args.command == "check-aws")
            versions[version] += 1
        routing_ok = expected_versions is None or versions.keys() == expected_versions
        if args.command == "check-aws":
            evidence["checked_at"] = datetime.now(timezone.utc).isoformat()
            evidence["result"] = "PASS" if routing_ok else "FAIL"
        print(json.dumps({
            **evidence,
            "traffic": "SIMULATED",
            "invoked": {"value": args.count, "kind": "MEASURED"},
            "executed_versions": {
                version: {"value": count, "kind": "MEASURED"}
                for version, count in sorted(versions.items(), key=lambda item: int(item[0]))
            },
        }))
        if not routing_ok:
            parser.exit(1, "Traffic did not reach exactly the two configured live versions\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
