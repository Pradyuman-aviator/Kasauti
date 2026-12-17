"""#10: static T0/T1 checks for bot-features; S1 fails them before any replay."""

import base64
import json
from unittest.mock import Mock

import pytest

from demo import outage_scenarios as outage
from demo.chillar_pay.outages import bot_features as bf
from kasauti.aws import handlers
from kasauti.rules.bot_features import (
    DECLARED_MAX_FEATURES,
    StaticValidationError,
    appconfig_validator,
    mine_unique_names,
    static_findings,
    validate_bot_features,
)
from kasauti.rules.static import blocking, static_check


def _raw(cfg):
    return json.dumps(cfg).encode()


def _ids(findings):
    return {(f["tier"], f["id"], f["effect"]) for f in findings}


def test_good_feature_file_passes_validator_and_static_checks():
    raw = _raw(bf.feature_file_v1())
    validate_bot_features(raw)
    appconfig_validator({"content": base64.b64encode(raw).decode()})
    assert static_findings(raw, history=outage.s1_history()) == []


def test_s1_fails_statically_before_replay():
    findings = outage.s1_static()
    assert _ids(blocking(findings)) == {
        ("T0", "bot-features-max-features", "BLOCKED"),
        ("T1", "bot-features-unique-names", "BLOCKED"),
    }
    t3 = [f for f in findings if f["tier"] == "T3"]
    assert t3 and all(f["effect"] == "PASS" for f in t3)          # historical max is advisory only


def test_s1_validator_rejects_the_candidate():
    raw = _raw(bf.feature_file_v2_no_filter())
    with pytest.raises(StaticValidationError, match="214 features > declared consumer limit 200"):
        appconfig_validator({"content": base64.b64encode(raw).decode()})


def test_declared_limit_not_historical_max_is_the_hard_limit():
    # 150 unique features: above the historical 107, below the declared 200 -> advisory only
    cfg = {"features": [{"name": f"g{i:03d}", "signal": i % 8, "weight": 0.01} for i in range(150)]}
    findings = static_findings(_raw(cfg), history=outage.s1_history())
    assert not blocking(findings)
    assert [f["tier"] for f in findings] == ["T3"]


def test_limit_comes_from_the_contract():
    inp = outage.s1_input(n=0)
    assert inp.contract.raw["limits"]["max_features"] == DECLARED_MAX_FEATURES
    tight = {**inp.contract.raw, "limits": {"max_features": 100}}
    assert _ids(static_check("bot-features", bf.feature_file_v1(), contract_raw=tight)) == {
        ("T0", "bot-features-max-features", "BLOCKED")}


def test_t1_uniqueness_needs_five_clean_versions():
    dup = {"features": [{"name": "a", "signal": 0, "weight": 0.1}] * 2}
    assert static_findings(_raw(dup), history=outage.s1_history(4)) == []       # too little support
    assert _ids(static_findings(_raw(dup), history=outage.s1_history(5))) == {
        ("T1", "bot-features-unique-names", "BLOCKED")}
    assert not mine_unique_names([dup, *outage.s1_history(5)]).enforced           # a historical violation


@pytest.mark.parametrize(("raw", "reason"), [
    (b'{"features": []}', "nonempty list"),
    (b'{"features": [{"name": "", "signal": 0, "weight": 0}]}', "nonempty name"),
    (b'{"features": [{"name": "a", "signal": -1, "weight": 0}]}', "signal"),
    (b'{"features": [{"name": "a", "signal": 0, "weight": "x"}]}', "weight"),
    (b'{"features": [], "features": []}', "duplicate object key"),
    (b'{"features":', "valid UTF-8 JSON"),
])
def test_malformed_files_are_t0_structure_findings(raw, reason):
    with pytest.raises(StaticValidationError, match=reason):
        validate_bot_features(raw)
    (finding,) = static_check("bot-features", raw)
    assert (finding["tier"], finding["id"], finding["effect"]) == ("T0", "bot-features-structure", "BLOCKED")


def test_stage1_handler_blocks_s1_before_replay(monkeypatch):
    event = {"app": "app", "env": "prod", "profile": "bot", "profile_name": "bot-features", "version": 2}
    cand, base = _raw(bf.feature_file_v2_no_filter()), _raw(bf.feature_file_v1())
    deps = Mock()
    monkeypatch.setattr(handlers, "_appconfig", Mock())
    monkeypatch.setattr(handlers, "_configuration", lambda *_: (cand, base, 1, [1]))
    monkeypatch.setattr(handlers, "_deps", lambda: deps)
    replay = Mock()
    monkeypatch.setattr(handlers, "verify", replay)

    result = handlers.verify_handler(event)
    assert result["verdict"] == "BLOCKED" and result["static_blocked"] is True
    replay.assert_not_called()
    record = deps.put_run.call_args.args[0]
    assert [r["id"] for r in record["reasons"]] == ["bot-features-max-features"]
    assert record["coverage"]["requests"] == 0


def test_s1_demo_reports_static_and_replay():
    out = outage.SCENARIOS["S1"]()
    assert out["verdict"] == "BLOCKED"
    assert {f["id"] for f in blocking(out["static"])} == {"bot-features-max-features", "bot-features-unique-names"}
    assert out["verify"]["verdict"] == "BLOCKED"
