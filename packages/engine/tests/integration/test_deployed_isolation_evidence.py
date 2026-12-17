import json
import sys
from io import BytesIO
from unittest.mock import Mock

import pytest

from kasauti.aws import replay
from kasauti.aws.sandbox_evidence import collect_evidence


def _clients():
    sandbox = "arn:aws:lambda:ap-south-1:123456789012:function:sandbox"
    lambda_client = Mock()
    lambda_client.get_function_configuration.side_effect = [
        {"FunctionName": "sandbox", "FunctionArn": sandbox, "Role": "sandbox-role",
         "VpcConfig": {"VpcId": "vpc-test", "SubnetIds": ["subnet-test"], "SecurityGroupIds": ["sg-test"]}},
        {"Environment": {"Variables": {"KASAUTI_SANDBOX_FUNCTION": "sandbox"}}},
    ]
    ec2 = Mock()
    ec2.describe_vpc_attribute.side_effect = lambda **args: {
        args["Attribute"][0].upper() + args["Attribute"][1:]: {"Value": False}
    }
    ec2.describe_route_tables.return_value = {"RouteTables": [{"Routes": [{"GatewayId": "local"}]}]}
    ec2.describe_vpc_endpoints.return_value = {"VpcEndpoints": []}
    ec2.describe_security_groups.return_value = {"SecurityGroups": [{
        "GroupId": "sg-test", "VpcId": "vpc-test", "IpPermissions": [],
        "IpPermissionsEgress": [{"IpRanges": [{"CidrIp": "127.0.0.1/32"}]}],
    }]}
    iam = Mock()
    iam.simulate_principal_policy.side_effect = lambda **args: {"EvaluationResults": [{
        "EvalActionName": args["ActionNames"][0], "EvalResourceName": "*", "EvalDecision": "implicitDeny",
    }]}
    return lambda_client, ec2, iam


@pytest.mark.skipif(sys.platform != "linux", reason="the probe batch uses a Linux fork worker")
def test_evidence_checks_all_four_families_and_passes_function_context_to_iam():
    lambda_client, ec2, iam = _clients()

    def invoke(**args):
        result = replay.sandbox_batch_handler(json.loads(args["Payload"]))
        return {"StatusCode": 200, "Payload": BytesIO(json.dumps(result).encode())}

    lambda_client.invoke.side_effect = invoke
    evidence = collect_evidence(lambda_client, ec2, iam, runner_function="runner", sandbox_function="sandbox")
    assert set(evidence) == {"network", "iam", "process", "dependency"}
    assert evidence["process"]["deliveries_per_child"] == [1, 1]
    assert evidence["network"]["socket_denied"]
    assert evidence["dependency"]["recorded_value_replayed"]
    assert evidence["iam"]["policy_simulation"]["label"] == "SIMULATED"
    context = iam.simulate_principal_policy.call_args.kwargs["ContextEntries"][0]
    assert context["ContextKeyName"] == "lambda:SourceFunctionArn"
    assert context["ContextKeyValues"][0].endswith(":function:sandbox")


def test_evidence_rejects_a_nonlocal_route_before_invocation():
    lambda_client, ec2, iam = _clients()
    ec2.describe_route_tables.return_value["RouteTables"][0]["Routes"].append({"GatewayId": "igw-disabled-control"})
    with pytest.raises(RuntimeError, match="nonlocal route"):
        collect_evidence(lambda_client, ec2, iam, runner_function="runner", sandbox_function="sandbox")
    lambda_client.invoke.assert_not_called()


def test_evidence_rejects_a_role_with_allowed_permissions():
    lambda_client, ec2, iam = _clients()
    iam.simulate_principal_policy.side_effect = None
    iam.simulate_principal_policy.return_value = {"EvaluationResults": [{
        "EvalActionName": "ec2:CreateNetworkInterface", "EvalResourceName": "*", "EvalDecision": "allowed",
    }]}
    with pytest.raises(RuntimeError, match="did not deny"):
        collect_evidence(lambda_client, ec2, iam, runner_function="runner", sandbox_function="sandbox")
    lambda_client.invoke.assert_not_called()
