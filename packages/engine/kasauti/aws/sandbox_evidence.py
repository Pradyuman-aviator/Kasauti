"""Collect read-only isolation evidence from a deployed synthetic replay stack."""

from __future__ import annotations

import argparse
import json
from typing import Any

from kasauti.sandbox.iam import verify_denied_permissions


def _check_network(ec2: Any, vpc: dict[str, Any]) -> dict[str, bool]:
    vpc_id = vpc.get("VpcId")
    group_ids = vpc.get("SecurityGroupIds")
    if not vpc_id or not vpc.get("SubnetIds") or not group_ids:
        raise RuntimeError("Sandbox does not have complete VPC attachment")
    for attribute, key in (("enableDnsSupport", "EnableDnsSupport"), ("enableDnsHostnames", "EnableDnsHostnames")):
        if ec2.describe_vpc_attribute(VpcId=vpc_id, Attribute=attribute)[key]["Value"]:
            raise RuntimeError("Sandbox VPC has DNS enabled")
    route_tables = ec2.describe_route_tables(Filters=[{"Name": "vpc-id", "Values": [vpc_id]}])
    if route_tables.get("NextToken") or not route_tables["RouteTables"] or any(
        route.get("GatewayId") != "local" for table in route_tables["RouteTables"] for route in table["Routes"]
    ):
        raise RuntimeError("Sandbox VPC has a nonlocal route or incomplete route evidence")
    endpoints = ec2.describe_vpc_endpoints(Filters=[{"Name": "vpc-id", "Values": [vpc_id]}])
    if endpoints.get("NextToken") or endpoints["VpcEndpoints"]:
        raise RuntimeError("Sandbox VPC has endpoints or incomplete endpoint evidence")
    groups = ec2.describe_security_groups(GroupIds=group_ids)["SecurityGroups"]
    if {group["GroupId"] for group in groups} != set(group_ids) or any(
        group.get("VpcId") != vpc_id or group["IpPermissions"] for group in groups
    ):
        raise RuntimeError("Sandbox security groups allow ingress or could not be verified")
    for group in groups:
        for permission in group["IpPermissionsEgress"]:
            if (
                permission.get("Ipv6Ranges") or permission.get("PrefixListIds") or permission.get("UserIdGroupPairs")
                or any(entry.get("CidrIp") != "127.0.0.1/32" for entry in permission.get("IpRanges", []))
            ):
                raise RuntimeError("Sandbox security group allows nonloopback egress")
    return {"dns_disabled": True, "local_routes_only": True, "no_vpc_endpoints": True, "loopback_egress_only": True}


def collect_evidence(
    lambda_client: Any, ec2: Any, iam: Any, *, runner_function: str, sandbox_function: str,
) -> dict[str, Any]:
    sandbox = lambda_client.get_function_configuration(FunctionName=sandbox_function)
    runner = lambda_client.get_function_configuration(FunctionName=runner_function)
    target = runner.get("Environment", {}).get("Variables", {}).get("KASAUTI_SANDBOX_FUNCTION")
    if not target or target not in {sandbox.get("FunctionName"), sandbox.get("FunctionArn")}:
        raise RuntimeError("Runner does not target the sandbox being audited")
    network = _check_network(ec2, sandbox.get("VpcConfig") or {})
    decisions = verify_denied_permissions(
        iam,
        sandbox["Role"],
        [("ec2:CreateNetworkInterface", "*"), ("s3:PutObject", "*"), ("kms:Sign", "*")],
        source_function_arn=sandbox["FunctionArn"],
    )

    families = ("network", "iam", "process", "process", "dependency")
    jobs = [{"handler": "isolation_probe", "request": {"family": family}, "snapshot": {}} for family in families]
    jobs[-1]["tape"] = [{"operation": "isolation.probe", "arguments": "{}", "result": '"recorded"'}]
    response = lambda_client.invoke(
        FunctionName=runner_function,
        InvocationType="RequestResponse",
        Payload=json.dumps({"source": "SIMULATED", "jobs": jobs}).encode(),
    )
    with response["Payload"] as payload:
        if response.get("FunctionError") or response.get("StatusCode") != 200:
            raise RuntimeError("Isolation probe Lambda invocation failed")
        result = json.load(payload)
    results = result.get("results") if isinstance(result, dict) else None
    if (
        not isinstance(results, list) or result.get("source") != "SIMULATED" or len(results) != len(families)
        or any(row.get("status") != "REPLAYED" or row.get("behaviour", {}).get("status") != 200 for row in results)
    ):
        raise RuntimeError("Isolation probes did not all replay successfully")
    probe_network, probe_iam, first, second, dependency = (row["behaviour"]["body"] for row in results)
    expected = [
        ("network", probe_network, {"socket_denied": True, "dns_denied": True}),
        ("iam", probe_iam, {"credential_environment_absent": True, "credential_files_disabled": True,
                           "metadata_disabled": True}),
        ("process", [first, second], [{"deliveries": 1}, {"deliveries": 1}]),
        ("dependency", dependency, {"value": "recorded"}),
    ]
    for name, observed, reference in expected:
        if observed != reference:
            raise RuntimeError(f"Sandbox {name} isolation probe failed")
    return {
        "network": {"label": "MEASURED", **network, **probe_network},
        "iam": {"label": "MEASURED", **probe_iam,
                "policy_simulation": {"label": "SIMULATED", "decisions": {action: decision for (action, _), decision in decisions.items()}}},
        "process": {"label": "MEASURED", "deliveries_per_child": [first["deliveries"], second["deliveries"]]},
        "dependency": {"label": "MEASURED", "recorded_value_replayed": True},
    }


def main() -> None:
    import boto3

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runner", required=True)
    parser.add_argument("--sandbox", required=True)
    parser.add_argument("--profile")
    parser.add_argument("--region")
    args = parser.parse_args()
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    print(json.dumps(collect_evidence(
        session.client("lambda"), session.client("ec2"), session.client("iam"),
        runner_function=args.runner, sandbox_function=args.sandbox,
    ), indent=2))


if __name__ == "__main__":
    main()
