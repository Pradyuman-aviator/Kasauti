import base64
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml

from demo.chillar_pay.data import risk_features_v42, risk_features_v43
from kasauti.aws import handlers
from kasauti.rules.risk_features import StaticValidationError, appconfig_validator, validate_risk_features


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
    root = Path(__file__).resolve().parents[2]
    resources = yaml.load((root / "infra/template.yaml").read_text(), Loader=yaml.BaseLoader)["Resources"]
    profile = resources["RiskFeaturesProfile"]
    schema, semantic = profile["Properties"]["Validators"]
    assert schema["Type"] == "JSON_SCHEMA"
    assert json.loads(schema["Content"])["properties"]["categories"]["minProperties"] == 1
    assert semantic == {"Type": "LAMBDA", "Content": "RiskFeaturesValidator.Arn"}
    assert profile["DependsOn"] == "RiskFeaturesValidatorPermission"
    assert resources["RiskFeaturesValidatorPermission"]["Properties"]["Principal"] == "appconfig.amazonaws.com"


def test_invalid_static_candidate_is_blocked_before_replay(monkeypatch):
    event = {"app": "app", "env": "staging", "profile": "risk", "profile_name": "risk-features", "version": 43}
    inp = SimpleNamespace(profile="risk-features", candidate_version=43, baseline_version=42)
    candidate = json.dumps(risk_features_v42() | {"categories": {}}).encode()
    deps = Mock()
    monkeypatch.setattr(handlers, "_inputs", lambda _: (inp, candidate, 42))
    monkeypatch.setattr(handlers, "_deps", lambda: deps)
    replay = Mock()
    monkeypatch.setattr(handlers, "verify", replay)

    result = handlers.verify_handler(event)
    assert result["verdict"] == "BLOCKED"
    assert result["static_blocked"] is True
    replay.assert_not_called()
    assert deps.put_run.call_args.args[0]["reasons"][0]["id"] == "risk-features-structure"
