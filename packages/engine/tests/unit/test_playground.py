"""Judge playground (#30, §13.1): real engine, safe inputs, limits. SIMULATED payments."""

from __future__ import annotations

import copy
import json

import pytest

from kasauti.playground import handler as ph
from kasauti.playground.limits import Limits, MemoryStore
from kasauti.playground.service import MAX_BODY_BYTES, handle


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    for k in ("KASAUTI_PLAYGROUND_DISABLED", "KASAUTI_PLAYGROUND_DAILY_CAP", "KASAUTI_TABLE",
              "KASAUTI_PLAYGROUND_KMS_KEY_ID"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("KASAUTI_PLAYGROUND_SECRET", "test-secret-0123456789abcdef")
    monkeypatch.setenv("KASAUTI_PLAYGROUND_ORIGIN", "https://judge.example")
    monkeypatch.setattr(ph, "_limits", Limits(capacity=100))


def lim(capacity: int = 100) -> Limits:
    return Limits(MemoryStore(), capacity=capacity)


def preset(pid: str) -> dict:
    body = handle({"action": "presets"})["body"]
    return copy.deepcopy(next(p for p in body["presets"] if p["id"] == pid))


def run_preset(pid: str, limits: Limits | None = None) -> dict:
    p = preset(pid)
    res = handle({"action": p["action"], **p["payload"]}, limits=limits or lim())
    assert res["status"] == 200, res
    return res["body"]


def test_presets_list_the_five_starting_points():
    ids = [p["id"] for p in handle({"action": "presets"})["body"]["presets"]]
    assert ids == ["N1", "N2", "S6", "TAMPER", "ALLATONCE"]


def test_flagship_preset_blocks_then_152_passes_and_153s_need_review():
    body = run_preset("N1")
    assert body["verdict"] == "BLOCKED"
    assert body["corpus"]["requests"] == 600
    assert [(r["kept"], r["of"], r["verdict"]) for r in body["repairs"]] == [
        (152, 154, "PASS"), (153, 154, "REVIEW_REQUIRED"), (153, 154, "REVIEW_REQUIRED")]
    assert {tuple(r["revert"]) for r in body["repairs"][1:]} == {
        ("device_rules.new_device.fallback",), ("device_rules.new_device.velocity_limit_per_hour",)}
    assert body["verify"]["verdict"] == "BLOCKED" and "options" in body["repair"]   # cli demo --json shape
    assert "SIMULATED" in body["simulated"]


def test_judge_edit_reverting_only_the_fallback_goes_to_a_human():
    cand = preset("N1")["payload"]["candidate"]
    cand["device_rules"]["new_device"]["fallback"] = "step_up"
    v = handle({"action": "verify", "profile": "risk-features", "candidate": cand}, limits=lim())["body"]
    assert v["verdict"] == "REVIEW_REQUIRED"


def test_judge_edit_reverting_both_device_edits_passes_and_deploys():
    cand = preset("N1")["payload"]["candidate"]
    cand["device_rules"]["new_device"]["fallback"] = "step_up"
    cand["device_rules"]["new_device"]["velocity_limit_per_hour"] = 6
    limits = lim()
    v = handle({"action": "verify", "profile": "risk-features", "candidate": cand}, limits=limits)["body"]
    assert v["verdict"] == "PASS" and v["repairs"] == []
    d = handle({"action": "deploy", "profile": "risk-features", "candidate": cand}, limits=limits)["body"]
    assert d["deployed"] is True
    assert [s["outcome"] for s in d["steps"]] == ["SIGNED", "ALLOWED"]
    assert d["steps"][0]["keyid"] == "kasauti-playground-local"      # the playground's own key


def test_blocked_candidate_is_never_attested():
    p = preset("N1")
    d = handle({"action": "deploy", **p["payload"]}, limits=lim())["body"]
    assert d["deployed"] is False and d["steps"][0]["outcome"] == "REFUSED"
    assert "nothing is attested" in d["steps"][0]["reason"]


def test_tamper_is_refused_by_broker_and_stage2():
    body = run_preset("TAMPER")
    assert body["verdict"] == "PASS" and body["deployed"] is False
    assert [s["outcome"] for s in body["steps"]] == ["SIGNED", "REFUSED", "REFUSED"]
    assert "no attestation" in body["steps"][1]["reason"]
    assert body["steps"][2]["by"] == "KasautiRefusal"


def test_all_at_once_is_refused():
    body = run_preset("ALLATONCE")
    assert body["deployed"] is False
    assert body["steps"][1]["outcome"] == "REFUSED"
    assert "AllAtOnce not allowed in prod" in body["steps"][1]["reason"]
    assert "no broker intent" in body["steps"][2]["reason"]


def test_pricing_unit_slip_and_scope_presets_block():
    n2 = run_preset("N2")
    assert n2["verdict"] == "BLOCKED"
    assert any(r.get("id") == "fee-at-most-3-percent" for r in n2["reasons"])
    s6 = run_preset("S6")
    assert s6["verdict"] == "BLOCKED" and s6["effect"] == 1100


def test_oversize_body_rejected():
    big = json.dumps({"action": "verify", "profile": "pricing", "pad": "x" * MAX_BODY_BYTES})
    res = handle(big.encode(), limits=lim())
    assert res["status"] == 400 and "65,536" in res["body"]["error"]


@pytest.mark.parametrize("raw, needle", [
    (b"{not json", "not valid JSON"),
    (b"[1, 2]", "JSON object"),
    (b'{"action": "verify", "profile": "pricing", "candidate": {"default": {"mdr_rate": NaN}, '
     b'"categories": {"5411": {"mdr_rate": 0.01}}}}', "finite numbers"),
    (b'{"action": "rm -rf"}', "unknown action"),
    (b'{"action": "verify", "profile": "../etc/passwd", "candidate": {}}', "profile must be one of"),
    (b'{"action": "verify", "profile": "pricing"}', "candidate is required"),
    (b'{"action": "verify", "profile": "pricing", "candidate": {"default": {"mdr_rate": 0.02}, '
     b'"categories": {"5411": {"mdr_rate": "1.8"}}}}', "must be a number"),
    (b'{"action": "verify", "profile": "pricing", "candidate": "__import__(\'os\')"}', "must be a JSON object"),
])
def test_malformed_and_wrong_type_inputs_rejected(raw, needle):
    res = handle(raw, limits=lim())
    assert res["status"] == 400 and needle in res["body"]["error"]


def test_risk_features_schema_is_strict():
    base = preset("N1")["payload"]["candidate"]
    cases = []
    c = copy.deepcopy(base)
    del c["device_rules"]["new_device"]
    cases.append((c, "missing: new_device"))
    c = copy.deepcopy(base)
    c["device_rules"]["new_device"]["velocity_limit_per_hour"] = "6"
    cases.append((c, "integer"))
    c = copy.deepcopy(base)
    c["device_rules"]["new_device"]["fallback"] = "approve_everything"
    cases.append((c, "fallback must be one of"))
    c = copy.deepcopy(base)
    next(iter(c["categories"].values()))["decline_threshold"] = True
    cases.append((c, "must be a number"))
    c = copy.deepcopy(base)
    c["handler"] = "lambda: 1"
    cases.append((c, "unknown key"))
    c = copy.deepcopy(base)
    c["categories"]["abcd"] = next(iter(c["categories"].values()))
    cases.append((c, "4-digit"))
    for cand, needle in cases:
        res = handle({"action": "verify", "profile": "risk-features", "candidate": cand}, limits=lim())
        assert res["status"] == 400 and needle in res["body"]["error"], (needle, res)
    res = handle({"action": "deploy", "profile": "risk-features", "candidate": base, "strategy": "Yolo"},
                 limits=lim())
    assert res["status"] == 400 and "strategy must be one of" in res["body"]["error"]


def test_rate_limit_kicks_in_on_the_sixth_verify():
    limits = lim(capacity=5)
    p = preset("N2")
    req = {"action": "verify", **p["payload"]}
    assert [handle(req, session="judge-1", limits=limits)["status"] for _ in range(5)] == [200] * 5
    sixth = handle(req, session="judge-1", limits=limits)
    assert sixth["status"] == 429 and "5 verifications per 10 minutes" in sixth["body"]["error"]
    assert sixth["body"]["retry_after"] > 0
    assert handle(req, session="judge-2", limits=limits)["status"] == 200        # buckets are per session
    assert handle({"action": "presets"}, session="judge-1", limits=limits)["status"] == 200


def test_bucket_refills_over_ten_minutes():
    now = [1000.0]
    limits = Limits(MemoryStore(), clock=lambda: now[0])
    for _ in range(5):
        limits.spend("s")
    with pytest.raises(Exception, match="Rate limit"):
        limits.spend("s")
    now[0] += 120                                    # one token every 2 minutes
    limits.spend("s")


def test_daily_cap(monkeypatch):
    monkeypatch.setenv("KASAUTI_PLAYGROUND_DAILY_CAP", "2")
    limits = lim()
    req = {"action": "verify", **preset("N2")["payload"]}
    assert handle(req, session="a", limits=limits)["status"] == 200
    assert handle(req, session="b", limits=limits)["status"] == 200
    third = handle(req, session="c", limits=limits)
    assert third["status"] == 503 and "daily budget" in third["body"]["error"]


def test_kill_switch_returns_503(monkeypatch):
    payload = preset("N2")["payload"]
    monkeypatch.setenv("KASAUTI_PLAYGROUND_DISABLED", "1")
    for req in ({"action": "presets"}, {"action": "verify", **payload}):
        res = handle(req, limits=lim())
        assert res["status"] == 503 and "kill switch" in res["body"]["error"]
    assert ph.lambda_handler(event("GET", "/presets"))["statusCode"] == 503


# ---- Lambda Function URL handler ---------------------------------------------------------------

def event(method: str, path: str, body: str | None = None, origin: str | None = None,
          cookies: list[str] | None = None) -> dict:
    headers = {"content-type": "application/json"}
    if origin:
        headers["origin"] = origin
    return {"rawPath": path, "body": body, "isBase64Encoded": False, "headers": headers,
            "cookies": cookies or [], "requestContext": {"http": {"method": method, "path": path}}}


def test_handler_session_cookie_and_cors():
    res = ph.lambda_handler(event("GET", "/presets", origin="https://judge.example"))
    assert res["statusCode"] == 200
    assert res["headers"]["Access-Control-Allow-Origin"] == "https://judge.example"
    cookie = res["cookies"][0]
    assert cookie.startswith("kpg_session=") and "HttpOnly" in cookie and "Secure" in cookie
    pair = cookie.split(";")[0]
    again = ph.lambda_handler(event("GET", "/presets", cookies=[pair]))
    assert "cookies" not in again                                   # a valid cookie is reused
    forged = pair.split(".")[0] + ".00000000000000000000000000000000"
    assert "cookies" in ph.lambda_handler(event("GET", "/presets", cookies=[forged]))
    other = ph.lambda_handler(event("GET", "/presets", origin="https://evil.example"))
    assert "Access-Control-Allow-Origin" not in other["headers"]
    pre = ph.lambda_handler(event("OPTIONS", "/verify", origin="https://judge.example"))
    assert pre["statusCode"] == 204 and pre["headers"]["Access-Control-Allow-Methods"]


def test_handler_routes_post_and_rejects_bad_requests(monkeypatch):
    bad = ph.lambda_handler(event("POST", "/verify", body="{\"profile\": \"pricing\", \"candidate\": 7}"))
    assert bad["statusCode"] == 400 and "JSON object" in json.loads(bad["body"])["error"]
    ev = event("POST", "/verify", body="{}")
    ev["headers"]["content-type"] = "text/plain"
    assert ph.lambda_handler(ev)["statusCode"] == 415
    body = json.dumps({"profile": "pricing", "candidate": preset("N2")["payload"]["candidate"]})
    ok = ph.lambda_handler(event("POST", "/verify", body=body))
    assert ok["statusCode"] == 200 and json.loads(ok["body"])["verdict"] == "BLOCKED"
    monkeypatch.delenv("KASAUTI_PLAYGROUND_SECRET")
    assert ph.lambda_handler(event("GET", "/presets"))["statusCode"] == 503
