"""Advisory verdict explanations: schema, grounding check, and fail-soft paths."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from demo.scenarios_local import n1_input
from kasauti.explain.llm import explain, projection, ungrounded_numbers
from kasauti.verify.engine import verify


@pytest.fixture(scope="module")
def record():
    return verify(n1_input(n=600)).record


class FakeClient:
    def __init__(self, text=None, stop="stop", raises=None):
        self.text, self.stop, self.raises, self.calls = text, stop, raises, []

    def create(self, **kw):
        self.calls.append(kw)
        if self.raises:
            raise self.raises
        if self.text == answer():
            props = kw["response_format"]["json_schema"]["schema"]["properties"]
            self.text = json.dumps({key: value["enum"][0] for key, value in props.items()})
        return {"choices": [{"finish_reason": self.stop, "message": {"content": self.text}}],
                "usage": {"prompt_tokens": 900, "completion_tokens": 180}}


def answer(**over):
    base = {
        "change": "The threshold changed.",
        "what_changed_in_behaviour": "Some decisions move from STEP_UP to APPROVE.",
        "who_is_affected": "Card and UPI payments; 600 requests were replayed.",
        "likely_cause": "Not in the record.",
    }
    return json.dumps({**base, **over})


def test_grounded_summary_is_returned_with_label(record):
    c = FakeClient(answer())
    out = explain(record, client=c, model="m")
    assert out["status"] == "ok" and out["summary"]["headline"].startswith("BLOCKED")
    assert "not evidence" in out["label"]
    sent = c.calls[0]
    assert sent["response_format"]["json_schema"]["schema"]["additionalProperties"] is False
    assert json.loads(sent["messages"][-1]["content"])["verdict"] == "BLOCKED"


def test_invented_numbers_are_rejected(record):
    out = explain(record, client=FakeClient(answer(who_is_affected="About 1.5% of 2,000 payments.")), model="m")
    assert out["status"] == "rejected" and "1.5" in out["reason"] and "2000" in out["reason"]
    assert "summary" not in out


def test_refusal_truncation_bad_json_and_schema_drift_fail_soft(record):
    assert explain(record, client=FakeClient(answer(), stop="refusal"), model="m")["status"] == "unavailable"
    assert explain(record, client=FakeClient(answer(), stop="max_tokens"), model="m")["status"] == "unavailable"
    assert explain(record, client=FakeClient("not json"), model="m")["status"] == "unavailable"
    drift = json.dumps({"headline": "x"})
    assert explain(record, client=FakeClient(drift), model="m")["reason"] == "answer did not match the schema"


def test_disabled_without_a_model(record, monkeypatch):
    monkeypatch.delenv("KASAUTI_EXPLAIN_MODEL", raising=False)
    assert explain(record, client=FakeClient(answer()))["status"] == "disabled"


def test_api_error_becomes_unavailable(record):
    anthropic = pytest.importorskip("anthropic")
    err = anthropic.APIConnectionError(request=SimpleNamespace(method="POST", url="https://x"))
    out = explain(record, client=FakeClient(raises=err), model="m")
    assert out["status"] == "unavailable" and out["reason"].startswith("APIConnectionError")


def test_projection_carries_evidence_only(record):
    p = projection({**record, "input": {"secret": "x"}, "corpus": "SIMULATED"})
    assert set(p) <= {"verdict", "stage", "versions", "coverage", "blast", "reasons", "uncertainty", "repair", "edits", "edits_partial"}
    assert ungrounded_numbers({"a": "v43 keeps 600 requests, p_42_00013"}, json.dumps(p)) == []


def test_summary_uses_final_verdict_and_accepted_concerns(record):
    c = FakeClient(answer())
    review = {"status": "ok", "decision": "escalate", "concerns": [{"why": "Missing class"}]}
    out = explain({**record, "engine_verdict": "PASS", "verdict": "REVIEW_REQUIRED", "review": review}, c, "fake")
    assert out["summary"]["headline"].startswith("REVIEW_REQUIRED")
    assert len(out["summary"]["steps"]) == 4
    sent = json.loads(c.calls[0]["messages"][-1]["content"])
    assert sent["engine_verdict"] == "PASS" and sent["verdict"] == "REVIEW_REQUIRED"
    assert sent["review"]["concerns"] == review["concerns"]
    assert explain(record, FakeClient(answer(change="Human review required")), "m")["status"] == "rejected"
