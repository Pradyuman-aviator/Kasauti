"""Advisory verdict explanations: schema, grounding check, and fail-soft paths."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from demo.scenarios_local import n1_input
from kasauti.explain.llm import SCHEMA, explain, projection, ungrounded_numbers
from kasauti.verify.engine import verify


@pytest.fixture(scope="module")
def record():
    return verify(n1_input(n=600)).record


class FakeClient:
    def __init__(self, text=None, stop="end_turn", raises=None):
        self.text, self.stop, self.raises, self.calls = text, stop, raises, []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        if self.raises:
            raise self.raises
        return SimpleNamespace(stop_reason=self.stop, content=[SimpleNamespace(type="text", text=self.text)],
                               usage=SimpleNamespace(input_tokens=900, output_tokens=180))


def answer(**over):
    base = {
        "headline": "BLOCKED: the contract no-new-risky-approvals is broken on 9 of 600 replayed payments.",
        "what_changed_in_behaviour": "Some decisions move from STEP_UP to APPROVE.",
        "who_is_affected": "Card and UPI payments; 600 requests were replayed.",
        "likely_cause": "Not in the record.",
        "suggested_next_step": "Run corrective repair and re-verify.",
    }
    return json.dumps({**base, **over})


def test_grounded_summary_is_returned_with_label(record):
    c = FakeClient(answer())
    out = explain(record, client=c, model="m")
    assert out["status"] == "ok" and out["summary"]["headline"].startswith("BLOCKED")
    assert "not evidence" in out["label"]
    sent = c.calls[0]
    assert sent["output_config"]["format"]["schema"] is SCHEMA
    assert json.loads(sent["messages"][0]["content"])["verdict"] == "BLOCKED"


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
    assert set(p) <= {"verdict", "stage", "versions", "coverage", "blast", "reasons", "uncertainty", "repair"}
    assert ungrounded_numbers({"a": "v43 keeps 600 requests, p_42_00013"}, json.dumps(p)) == []
