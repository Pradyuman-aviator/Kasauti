import copy
import json
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml

from kasauti.aws.handlers import attest_handler
from kasauti.cli import main
from kasauti.explain import llm as explain
from kasauti.paths import TEMPLATE
from kasauti.review.llm import MODEL_ENV, TOPICS, apply_review, review, review_handler
from kasauti.verify.engine import ORDER
from kasauti.verify.evidence import edit_evidence

FIELD = "categories.5411.mdr_rate"
RECORD = {"verdict": "PASS", "coverage": {"requests": 50, "raw": "SENTINEL"},
          "input": {"password": "SENTINEL"}, "reasons": [{"id": "rule", "examples": ["req_1"]}],
          "edits": [{"field": FIELD, "kind": "change", "from": 0.01, "to": 0.02},
                    {"field": "api_key", "kind": "change", "to": "SENTINEL"}]}


def answer():
    return {"decision": "escalate",
            "steps": [{"topic": t, "text": "Limited coverage.", "cites": [FIELD]} for t in TOPICS],
            "concerns": [{"field": FIELD, "why": "Check the missing class.", "cites": [FIELD]}]}


def client(data, stop="stop"):
    c = Mock()
    c.create.return_value = {"choices": [{"finish_reason": stop, "message": {"content": json.dumps(data)}}]}
    return c


@pytest.mark.parametrize("verdict", ORDER)
@pytest.mark.parametrize("decision", ["agree", "escalate"])
def test_decision_matrix(verdict, decision):
    record = {**RECORD, "verdict": verdict, "repair": {"options": ["SENTINEL"]}}
    previous = copy.deepcopy(record)
    c = client({**answer(), "decision": decision})
    result = review(record, c, "fake")
    assert result["status"] == "ok"
    sent = c.create.call_args.kwargs
    assert sent["temperature"] == 0 and sent["response_format"]["json_schema"]["strict"]
    schema = sent["response_format"]["json_schema"]["schema"]
    assert FIELD in schema["properties"]["concerns"]["items"]["properties"]["field"]["enum"]
    source = sent["messages"][-1]["content"]
    assert "SENTINEL" not in source and "api_key" not in source
    assert record == previous
    assert apply_review(verdict, result) == (
        "REVIEW_REQUIRED" if verdict == "PASS" and decision == "escalate" else verdict)


@pytest.mark.parametrize("mutate", [
    lambda a: a["steps"].reverse(), lambda a: a["steps"].pop(),
    lambda a: a["steps"][0].update(cites=["missing"]),
    lambda a: a["concerns"].clear(), lambda a: a["concerns"].append({}),
    lambda a: a["concerns"][0].update(field="unknown"),
    lambda a: a["concerns"][0].update(cites=["req_1"]),
    lambda a: a["concerns"][0].update(cites=[FIELD, "invented"]),
    lambda a: a["concerns"][0].update(why="50% changed"),
    lambda a: a["steps"][0].update(text="Changed by -50"),
    lambda a: a["steps"][0].update(text="100 requests"),
    lambda a: a.update(verdict="PASS"), lambda a: a.update(decision="BLOCKED"),
])
def test_rejected(mutate):
    data = answer()
    mutate(data)
    result = review(RECORD, client(data), "fake")
    assert result["status"] == "rejected" and "decision" not in result
    assert apply_review("PASS", result) == "PASS"


def test_unavailable(monkeypatch):
    monkeypatch.delenv(MODEL_ENV, raising=False)
    c = client(answer())
    assert review(RECORD, c)["status"] == "unavailable"
    c.create.assert_not_called()
    for stop in ("refusal", "max_tokens"):
        assert review(RECORD, client(answer(), stop), "fake")["status"] == "unavailable"
    c.create.side_effect = TimeoutError("SENTINEL")
    result = review(RECORD, c, "fake")
    assert result["status"] == "unavailable" and "SENTINEL" not in str(result)


def test_escaped_and_sensitive_edits():
    inp = SimpleNamespace(baseline={"a.b": 1}, candidate={"a.b": 2, "secret": "SENTINEL"})
    evidence = edit_evidence(inp, None)
    assert evidence == {"edits": [{"field": r"a\.b", "kind": "change", "coverage": "unknown"}],
                        "edits_partial": True}


def test_cli(tmp_path, monkeypatch, capsys):
    path = tmp_path / "demo.json"
    path.write_text(json.dumps({"verify": RECORD}))
    monkeypatch.setattr(explain, "make_client", lambda: client(answer()))
    assert main(["review", str(path), "--json", "--model", "fake"]) == 0
    assert json.loads(capsys.readouterr().out)["final_verdict"] == "REVIEW_REQUIRED"


def test_handlers_store_applied_review_before_explain(monkeypatch):
    table = Mock()
    table.get_item.return_value = {"Item": {"record": json.dumps(RECORD)}}
    sdk = Mock()
    sdk.resource.return_value.Table.return_value = table
    monkeypatch.setitem(sys.modules, "boto3", sdk)
    monkeypatch.setenv("KASAUTI_TABLE", "test")
    monkeypatch.setenv(MODEL_ENV, "fake")
    monkeypatch.setattr(explain, "make_client", lambda: client(answer()))
    event = {"run_id": "x", "verdict": "PASS"}
    event["review"] = review_handler(event)
    assert event["review"]["status"] == "ok"
    table.update_item.assert_not_called()
    event["verdict"] = "REVIEW_REQUIRED"
    monkeypatch.setattr(explain, "explain", Mock(side_effect=TimeoutError))
    with pytest.raises(TimeoutError):
        explain.explain_handler(event)
    write = table.update_item.call_args.kwargs
    assert write["Key"] == {"pk": "RUN#x", "sk": "REVIEW"}
    values = write["ExpressionAttributeValues"]
    assert (values[":e"], values[":f"]) == ("PASS", "REVIEW_REQUIRED")
    with pytest.raises(ValueError):
        attest_handler(event)


def test_state_machine():
    resources = yaml.load(TEMPLATE.read_text(), Loader=yaml.BaseLoader)["Resources"]
    states = resources["VerifyStateMachine"]["Properties"]["Definition"]["States"]
    assert states["Verify"]["Next"] == "Review"
    assert states["Review"]["Catch"] == [{"ErrorEquals": ["States.ALL"], "Next": "Explain",
                                           "ResultPath": "$.review_error"}]
    assert states["Explain"]["Catch"][0]["Next"] == states["Explain"]["Next"] == "Decide"
    assert states["Review"]["ResultPath"] == "$.review"
    assert states["Review"]["Next"] == "CheckReview"
    assert states["CheckReview"]["Default"] == states["Escalate"]["Next"] == "Explain"
    assert states["Escalate"]["ResultPath"] == "$.verdict"
    rule, = states["CheckReview"]["Choices"]
    assert rule["Next"] == "Escalate"
    assert {c["Variable"]: c["StringEquals"] for c in rule["And"]} == {
        "$.verdict": "PASS", "$.review.status": "ok", "$.review.decision": "escalate"}
    routes = {c["StringEquals"]: c["Next"] for c in states["Decide"]["Choices"] if "StringEquals" in c}
    assert routes[states["Escalate"]["Result"]] == "NeedsReview"
    assert routes["PASS"] == "Attest" and routes["BLOCKED"] == "Repair"
    assert states["Decide"]["Default"] == "Inconclusive"
    policy = resources["ReviewRole"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"]
    assert any(s["Effect"] == "Deny" and set(s["Action"]) == {"appconfig:StartDeployment", "kms:Sign"}
               for s in policy)


def test_oversize_run_remains_json():
    from kasauti.aws.adapters import AwsDeps

    table = Mock()
    deps = AwsDeps(table, None, None, {})
    deps.put_run({**RECORD, "notes": ["x" * 400_000]})
    stored = json.loads(table.put_item.call_args.kwargs["Item"]["record"])
    assert stored["partial"] and stored["verdict"] == "PASS"
    assert stored["edits"][0]["field"] == FIELD


def test_pass_attestation_excludes_prose(monkeypatch):
    from kasauti.aws import handlers

    ac = Mock()
    ac.get_content.return_value = b"{}"
    deps = Mock()
    sign = Mock()
    monkeypatch.setenv("KASAUTI_SIGNER_KEY", "test")
    monkeypatch.setattr(handlers, "_appconfig", lambda: ac)
    monkeypatch.setattr(handlers, "_deps", lambda: deps)
    monkeypatch.setattr(handlers, "policy_digest", lambda _: "policy")
    monkeypatch.setattr(handlers, "strategy_digest", lambda _: "strategy")
    monkeypatch.setattr(handlers, "KmsSigner", Mock())
    monkeypatch.setattr(handlers, "sign_statement", sign)
    attest_handler({"verdict": "PASS", "engine_verdict": "PASS", "app": "a", "env": "e", "env_name": "prod",
                    "profile": "p", "profile_name": "pricing", "version": 2, "strategy": "s", "run_id": "x",
                    "review": {"status": "ok", "decision": "agree", "steps": ["SENTINEL"]}})
    sign.assert_called_once()
    statement = sign.call_args.args[0]
    assert statement["predicate"]["evidence"] == {"run": "x", "engine_verdict": "PASS", "final_verdict": "PASS"}
    assert "SENTINEL" not in str(statement)


def test_real_engine_pass_with_no_reasons_can_be_reviewed():
    from demo.scenarios_local import n1_input
    from kasauti.verify.engine import verify

    inp = n1_input(n=60)
    inp.candidate = copy.deepcopy(inp.baseline)
    inp.candidate["categories"]["5411"]["decline_threshold"] += 0.0001
    record = verify(inp).record
    assert record["verdict"] == "PASS" and not record["reasons"]
    edit, = record["edits"]
    assert edit["coverage"] == "exercised"
    response = json.loads(json.dumps(answer()).replace(FIELD, edit["field"]))
    assert apply_review("PASS", review(record, client(response), "fake")) == "REVIEW_REQUIRED"
    response["concerns"][0]["cites"] = ["invented"]
    assert apply_review("PASS", review(record, client(response), "fake")) == "PASS"
