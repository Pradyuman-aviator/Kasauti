import base64
import json
from unittest.mock import Mock

import pytest
import yaml

from demo.chillar_pay.data import risk_features_v42, risk_features_v43
from kasauti.aws import handlers
from kasauti.aws.adapters import AwsAppConfig
from kasauti.paths import TEMPLATE
from kasauti.rules.risk_features import StaticValidationError, appconfig_validator, validate_risk_features
from kasauti.rules.structure import mine_structure


@pytest.mark.parametrize("generator", [risk_features_v42, risk_features_v43])
def test_validation_keeps_demo_configs_and_the_n1_candidate(generator):
    raw = json.dumps(generator()).encode()
    validate_risk_features(raw)
    appconfig_validator({"content": base64.b64encode(raw).decode()})


@pytest.mark.parametrize(
    ("updates", "reason"),
    [
        ({"categories": {}}, "categories must be a nonempty object"),
        ({"categories": {"5411": {"base_risk": 0.1, "step_up_threshold": 0.7, "decline_threshold": 0.4}}},
         "ascending order"),
        ({"device_rules": {"new_device": {"velocity_limit_per_hour": True, "fallback": "inherit"}}},
         "nonnegative integer"),
        ({"device_rules": {"new_device": {"velocity_limit_per_hour": 6, "fallback": []}}},
         "fallback is invalid"),
    ],
)
def test_static_check_refuses_invalid_shapes(updates, reason):
    raw = json.dumps(risk_features_v42() | updates).encode()
    with pytest.raises(StaticValidationError, match=reason):
        appconfig_validator({"content": base64.b64encode(raw).decode()})


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        (b'{"categories": {}, "categories": {}}', "duplicate object key"),
        (b'{"categories": NaN}', "invalid JSON constant"),
        (b'{"categories":', "valid UTF-8 JSON"),
    ],
)
def test_invalid_json_is_rejected(raw, reason):
    with pytest.raises(StaticValidationError, match=reason):
        validate_risk_features(raw)


def test_cloudformation_declares_both_validators_and_permission():
    resources = yaml.load(TEMPLATE.read_text(), Loader=yaml.BaseLoader)["Resources"]
    profile = resources["RiskFeaturesProfile"]
    schema, semantic = profile["Properties"]["Validators"]
    assert schema["Type"] == "JSON_SCHEMA"
    assert json.loads(schema["Content"])["properties"]["categories"]["minProperties"] == 1
    assert semantic == {"Type": "LAMBDA", "Content": "RiskFeaturesValidator.Arn"}
    assert profile["DependsOn"] == "RiskFeaturesValidatorPermission"
    assert resources["RiskFeaturesValidatorPermission"]["Properties"]["Principal"] == "appconfig.amazonaws.com"


@pytest.mark.parametrize("candidate", [b'{"categories":{}}', b'{"categories":'])
def test_invalid_static_candidate_is_blocked_before_replay(monkeypatch, candidate):
    event = {"app": "app", "env": "staging", "profile": "risk", "profile_name": "risk-features", "version": 43}
    deps = Mock()
    monkeypatch.setattr(handlers, "_appconfig", Mock())
    monkeypatch.setattr(handlers, "_configuration", lambda *_: (candidate, b"{}", 42, [42, 41]))
    monkeypatch.setattr(handlers, "_deps", lambda: deps)
    replay = Mock()
    monkeypatch.setattr(handlers, "verify", replay)

    result = handlers.verify_handler(event)
    assert result["verdict"] == "BLOCKED"
    assert result["static_blocked"] is True
    replay.assert_not_called()
    assert deps.put_run.call_args.args[0]["reasons"][0]["id"] == "risk-features-structure"
    assert deps.put_run.call_args.args[0]["coverage"]["requests"] == 0


def test_mining_uses_shared_fields_and_ignores_variable_category_keys():
    versions = [
        {"metadata": {"edition": 1, "optional": True}, "categories": {"a": {}}},
        {"metadata": {"edition": 1.1}, "categories": {"a": {}, "b": {}}},
    ]
    assert mine_structure(versions[:1]) == []
    mined = mine_structure(versions, variable_key_paths=frozenset({("categories",)}))
    assert [rule.path for rule in mined] == [("categories",), ("metadata",), ("metadata", "edition")]
    assert mined[-1].finding({"metadata": {"edition": True}})["observed"] == "bool"
    assert mined[-1].finding({"metadata": {"edition": 2}}) is None


def test_stage1_reviews_drift_mined_from_distinct_trusted_deployments(monkeypatch):
    event = {"app": "app", "env": "staging", "profile": "risk", "profile_name": "risk-features",
             "version": 43, "corpus_n": 2}
    snapshots = {n: risk_features_v42() | {"release": n} for n in (41, 42)}
    snapshots[43] = risk_features_v42()
    client = Mock(spec=AwsAppConfig)
    client.deployed_versions.return_value = [42, 41]
    client.get_content.side_effect = lambda app, profile, version: json.dumps(snapshots[version]).encode()
    deps = Mock()
    monkeypatch.setattr(handlers, "_appconfig", lambda: client)
    monkeypatch.setattr(handlers, "_deps", lambda: deps)
    result = handlers.verify_handler(event)
    assert result["verdict"] == "REVIEW_REQUIRED"
    assert result["static_blocked"] is False
    assert [c.args[2] for c in client.get_content.call_args_list] == [43, 42, 41]
    reasons = deps.put_run.call_args.args[0]["reasons"]
    assert any(r.get("id") == "unexercised-change" and "release" in r["paths"] for r in reasons)
    findings = [r for r in reasons if "tier" in r]
    assert [(f["tier"], f["field"], f["observed"], f["observations"]) for f in findings] == [
        ("T1", "release", "missing", 2)
    ]


def test_appconfig_history_deduplicates_completed_revisions_and_filters_profile():
    client = Mock()
    rows = [(9, "COMPLETE", "risk", 42), (8, "COMPLETE", "risk", 42), (7, "COMPLETE", "risk", 41),
            (10, "DEPLOYING", "risk", 43), (11, "COMPLETE", "pricing", 43)]
    client.list_deployments.return_value = {"Items": [
        {"DeploymentNumber": number, "State": state, "ConfigurationProfileId": profile, "ConfigurationVersion": version}
        for number, state, profile, version in rows
    ]}
    assert AwsAppConfig(client).deployed_versions("app", "env", "risk") == [42, 41]
