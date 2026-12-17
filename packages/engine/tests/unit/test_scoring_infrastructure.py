from pathlib import Path

import yaml


def test_scoring_alias_routes_to_current_and_retained_previous_version():
    root = Path(__file__).resolve().parents[2]
    template = yaml.load((root / "infra/template.yaml").read_text(), Loader=yaml.BaseLoader)
    resources = template["Resources"]
    scoring = resources["ScoringFunction"]["Properties"]
    assert scoring["Handler"] == "demo.chillar_pay.score_payment.handler"
    assert scoring["Environment"]["Variables"]["KASAUTI_ENV"] == "staging"
    assert "KASAUTI_SCORING_REVISION" in scoring["Environment"]["Variables"]
    assert scoring["Layers"] == ["ScoringAgentLayerArn"]
    policy = scoring["Policies"][0]["Statement"][0]
    assert policy["Action"] == ["appconfig:StartConfigurationSession", "appconfig:GetLatestConfiguration"]
    assert "environment/${StagingEnv}/configuration/${RiskFeaturesProfile}" in policy["Resource"]
    assert resources["ScoringVersion"]["UpdateReplacePolicy"] == "Retain"
    alias = resources["ScoringLiveAlias"]["Properties"]
    assert alias["FunctionVersion"] == "ScoringVersion.Version"
    assert alias["Name"] == "live"
    assert alias["RoutingConfig"] == [
        "HasPreviousScoringVersion",
        {"AdditionalVersionWeights": [{"FunctionVersion": "PreviousScoringVersion", "FunctionWeight": "0.5"}]},
        "AWS::NoValue",
    ]
