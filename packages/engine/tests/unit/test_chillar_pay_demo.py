import io
import json
from unittest.mock import Mock

import pytest

from demo.chillar_pay import data, score_payment
from demo.chillar_pay.__main__ import main
from kasauti.diff.units import diff


def test_config_command_emits_unchanged_versions_with_expected_edits(capsys):
    main(["config", "--version", "42"])
    baseline = json.loads(capsys.readouterr().out)
    main(["config"])
    candidate = json.loads(capsys.readouterr().out)

    assert baseline == data.risk_features_v42()
    assert candidate == data.risk_features_v43(baseline)
    assert baseline == data.risk_features_v42()
    assert len(diff(baseline, candidate)) == 154


def test_traffic_command_is_reproducible_and_emits_one_event_per_line(capsys):
    args = ["traffic", "--count", "3", "--seed", "7"]
    main(args)
    first_run = capsys.readouterr().out
    main(args)
    assert capsys.readouterr().out == first_run
    assert [json.loads(line) for line in first_run.splitlines()] == data.traffic(3, 7)


def test_zero_count_needs_no_client_and_negative_count_is_rejected(capsys):
    main(["traffic", "--count", "0", "--function", "chillar-pay-score"])
    result = json.loads(capsys.readouterr().out)
    assert result["invoked"] == {"value": 0, "kind": "MEASURED"}
    with pytest.raises(SystemExit) as error:
        main(["traffic", "--count", "-1"])
    assert error.value.code == 2


def test_traffic_invokes_live_alias_and_closes_response_payload(capsys):
    payload = io.BytesIO(b'{"statusCode":200}')
    client = Mock()
    client.invoke.return_value = {"Payload": payload, "ExecutedVersion": "1"}

    main(["traffic", "--count", "1", "--function", "chillar-pay-score"], lambda_client=client)

    client.invoke.assert_called_once_with(
        FunctionName="chillar-pay-score",
        Qualifier="live",
        InvocationType="RequestResponse",
        Payload=json.dumps(data.traffic(1)[0]).encode(),
    )
    assert payload.closed
    assert json.loads(capsys.readouterr().out)["invoked"]["value"] == 1


def test_live_traffic_counts_each_executed_version(capsys):
    client = Mock()
    client.invoke.side_effect = [
        {"Payload": io.BytesIO(b'{"statusCode":200}'), "ExecutedVersion": version}
        for version in ("2", "10", "2")
    ]

    main(["traffic", "--count", "3", "--function", "chillar-pay-score"], lambda_client=client)

    assert json.loads(capsys.readouterr().out)["executed_versions"] == {
        "2": {"value": 2, "kind": "MEASURED"},
        "10": {"value": 1, "kind": "MEASURED"},
    }


@pytest.mark.parametrize(("observed", "exit_code"), [(("2", "10"), 0), (("2", "2"), 1), (("2", "3"), 1)])
def test_verify_routing_checks_configured_and_observed_versions(observed, exit_code, capsys):
    client = Mock()
    client.get_alias.return_value = {
        "FunctionVersion": "2",
        "RoutingConfig": {"AdditionalVersionWeights": {"10": 0.2}},
    }
    client.invoke.side_effect = [
        {"Payload": io.BytesIO(b'{"statusCode":200}'), "ExecutedVersion": version}
        for version in observed
    ]
    args = ["traffic", "--count", "2", "--function", "score", "--verify-routing"]
    if exit_code:
        with pytest.raises(SystemExit) as error:
            main(args, lambda_client=client)
        assert error.value.code == exit_code
    else:
        assert main(args, lambda_client=client) == 0
    client.get_alias.assert_called_once_with(FunctionName="score", Name="live")
    assert set(json.loads(capsys.readouterr().out)["executed_versions"]) == set(observed)


@pytest.mark.parametrize("weight", [None, 0, 1])
def test_verify_routing_rejects_single_version_alias_before_invoking(weight):
    client = Mock()
    client.get_alias.return_value = {"FunctionVersion": "2"}
    if weight is not None:
        client.get_alias.return_value["RoutingConfig"] = {"AdditionalVersionWeights": {"10": weight}}
    with pytest.raises(RuntimeError, match="two published versions"):
        main(["traffic", "--count", "2", "--function", "score", "--verify-routing"], lambda_client=client)
    client.invoke.assert_not_called()


@pytest.mark.parametrize(
    "response,error",
    [
        ({"FunctionError": "Unhandled", "Payload": b"{}"}, "Lambda reported Unhandled"),
        ({"Payload": b'{"statusCode":500}'}, "Unexpected Lambda response"),
        ({"Payload": b"null"}, "Unexpected Lambda response"),
        ({"Payload": b"not-json"}, "Invalid Lambda response"),
        ({"Payload": b'{"statusCode":200}'}, "Missing numbered Lambda version"),
        ({"Payload": b'{"statusCode":200}', "ExecutedVersion": "$LATEST"}, "Missing numbered Lambda version"),
    ],
)
def test_traffic_stops_on_failed_lambda_response(response, error):
    client = Mock()
    client.invoke.return_value = {**response, "Payload": io.BytesIO(response["Payload"])}

    with pytest.raises(RuntimeError, match=error):
        main(["traffic", "--count", "2", "--function", "chillar-pay-score"], lambda_client=client)

    assert client.invoke.call_count == 1


def test_publish_command_reports_hosted_version(capsys):
    client = Mock()
    client.create_hosted_configuration_version.return_value = {"VersionNumber": 17}

    main(
        ["publish-v43", "--application-id", "app", "--profile-id", "profile", "--latest-version-number", "16"],
        appconfig_client=client,
    )

    assert json.loads(capsys.readouterr().out) == {"hosted_version": {"value": 17, "kind": "MEASURED"}}
    assert client.create_hosted_configuration_version.call_args.kwargs["LatestVersionNumber"] == 16


@pytest.mark.parametrize(
    "kyc,velocity,version,expected",
    [
        ("PENDING", 7, 43, "kyc_unverified"),
        ("VERIFIED", 7, 42, "new_device_velocity"),
        ("VERIFIED", 6, 42, "new_device_step_up"),
        ("VERIFIED", 7, 43, "new_device_inherit"),
    ],
)
def test_score_payment_guard_order_and_velocity_boundary(kyc, velocity, version, expected):
    event = data.traffic(1)[0]
    event.update(kyc_status=kyc, velocity_1h=velocity, device={"is_new": True})
    config = data.risk_features_v42() if version == 42 else data.risk_features_v43()

    assert score_payment.decide(event, config)["reason"] == expected


def _acceptance_clients():
    stack = Mock(spec=["describe_stacks"])
    outputs = {"ScoringFunctionName": "score", "ScoringPublishedVersion": "2",
               "ApplicationId": "app", "RiskFeaturesProfileId": "risk"}
    stack.describe_stacks.return_value = {"Stacks": [{"Outputs": [
        {"OutputKey": k, "OutputValue": v} for k, v in outputs.items()
    ]}]}
    config = Mock(spec=["get_hosted_configuration_version"])
    config.get_hosted_configuration_version.return_value = {
        "VersionNumber": 17, "Content": io.BytesIO(json.dumps(data.risk_features_v43()).encode()),
    }
    scoring = Mock(spec=["invoke", "get_alias"])
    scoring.get_alias.return_value = {"FunctionVersion": "2", "RoutingConfig": {"AdditionalVersionWeights": {"1": 0.5}}}
    return {"stack_client": stack, "appconfig_client": config, "lambda_client": scoring}


CHECK = ["check-aws", "--stack", "demo", "--hosted-version", "17", "--count", "2"]


@pytest.mark.parametrize("versions,expected", [(("1", "2"), "PASS"), (("1", "1"), "FAIL"), (("2", "3"), "FAIL")])
def test_acceptance_runs_simulated_scoring_through_live_alias(versions, expected, capsys):
    from kasauti.configaccess import config_override

    clients = _acceptance_clients()
    observed = iter(versions)

    def invoke(**kwargs):
        assert kwargs["FunctionName"] == "score" and kwargs["Qualifier"] == "live"
        with config_override({"risk-features": {"data": data.risk_features_v42()}}):
            result = score_payment.handler(json.loads(kwargs["Payload"]))
        return {"Payload": io.BytesIO(json.dumps(result).encode()), "ExecutedVersion": next(observed)}

    clients["lambda_client"].invoke.side_effect = invoke
    if expected == "FAIL":
        with pytest.raises(SystemExit) as error:
            main(CHECK, **clients)
        assert error.value.code == 1
    else:
        assert main(CHECK, **clients) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["result"] == expected
    assert report["changed_paths"] == {"value": 154, "kind": "MEASURED"}
    assert report["traffic"] == "SIMULATED"
    assert report["hosted_version"]["value"] == 17
    assert set(report["executed_versions"]) == set(versions)
    clients["appconfig_client"].get_hosted_configuration_version.assert_called_once_with(
        ApplicationId="app", ConfigurationProfileId="risk", VersionNumber=17,
    )


def test_acceptance_rejects_wrong_candidate_before_traffic():
    clients = _acceptance_clients()
    content = io.BytesIO(json.dumps(data.risk_features_v42()).encode())
    clients["appconfig_client"].get_hosted_configuration_version.return_value["Content"] = content
    with pytest.raises(RuntimeError, match="does not match"):
        main(CHECK, **clients)
    assert content.closed
    clients["lambda_client"].invoke.assert_not_called()


def test_acceptance_rejects_non_scoring_response():
    clients = _acceptance_clients()
    clients["lambda_client"].invoke.return_value = {"Payload": io.BytesIO(b'{"statusCode":200}'), "ExecutedVersion": "2"}
    with pytest.raises(RuntimeError, match="Missing scoring decision"):
        main(CHECK, **clients)


@pytest.mark.parametrize("problem", ["missing-outputs", "wrong-alias", "too-few-events"])
def test_acceptance_checks_prerequisites_before_traffic(problem):
    clients = _acceptance_clients()
    args = CHECK
    if problem == "missing-outputs":
        clients["stack_client"].describe_stacks.return_value = {"Stacks": [{}]}
    elif problem == "wrong-alias":
        clients["lambda_client"].get_alias.return_value["FunctionVersion"] = "3"
    else:
        args = [*CHECK[:-1], "1"]
    with pytest.raises(SystemExit) as error:
        main(args, **clients)
    assert error.value.code == 2
    clients["lambda_client"].invoke.assert_not_called()
