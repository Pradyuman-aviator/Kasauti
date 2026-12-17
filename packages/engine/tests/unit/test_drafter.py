"""LLM rule drafting: the model proposes, replay checks every proposal, nothing is enforced."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from demo.scenarios_local import n1_input
from kasauti.rules.draftcheck import DraftBench
from kasauti.rules.drafter import SCHEMA, draft, prompt

REAL = ("decision == APPROVE implies kyc_status == VERIFIED and "
        "(not device.is_new or velocity_1h <= limit_or_default)")


@pytest.fixture(scope="module")
def bench():
    inp = n1_input(n=300)
    return DraftBench(handler=inp.handler, profile=inp.profile, contract=inp.contract,
                      corpus=inp.corpus, good={42: inp.baseline}, bad={43: inp.candidate})


class FakeClient:
    def __init__(self, rules=None, text=None, stop="end_turn", raises=None):
        self.text = text if text is not None else json.dumps({"rules": rules or []})
        self.stop, self.raises, self.calls = stop, raises, []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        if self.raises:
            raise self.raises
        return SimpleNamespace(stop_reason=self.stop, content=[SimpleNamespace(type="text", text=self.text)],
                               usage=SimpleNamespace(input_tokens=2000, output_tokens=300))


def _r(rid, rule):
    return {"id": rid, "rule": rule, "rationale": "because"}


def test_every_proposal_is_checked_and_only_candidates_reach_the_patch(bench):
    client = FakeClient([
        _r("approve-needs-kyc-and-velocity", REAL),
        _r("never-approve", "decision != APPROVE"),
        _r("rce", "__import__('os').system('id')"),
        _r("score-in-range", "risk_score >= 0"),
        _r("no-new-risky-approvals", "risk_score <= 1"),    # clashes with an existing id: renamed
        _r("Bad Id!", "risk_score <= 1"),
    ])
    out = draft(bench, client=client, model="m")
    assert out["status"] == "ok"
    by = {d["id"]: d for d in out["drafts"]}
    assert by["approve-needs-kyc-and-velocity"]["status"] == "CANDIDATE"
    assert by["never-approve"]["status"] == "REJECTED" and by["rce"]["status"] == "REJECTED"
    assert by["score-in-range"]["status"] == "NO_EFFECT"
    assert "no-new-risky-approvals" not in by and {"draft-5", "draft-6"} <= set(by)
    assert out["counts"] == {"CANDIDATE": 1, "NO_EFFECT": 3, "REJECTED": 2}
    assert "approve-needs-kyc-and-velocity" in out["patch"] and "never-approve" not in out["patch"]
    rec = by["approve-needs-kyc-and-velocity"]["rule_record"]
    assert rec["state"] == "PROPOSED" and rec["tier"] == "T3"
    assert "rule_record" not in by["never-approve"]
    kw = client.calls[0]
    assert kw["output_config"]["format"]["schema"] == SCHEMA and kw["model"] == "m"


def test_prompt_shows_samples_and_contract_but_not_the_config(bench):
    body = json.loads(prompt(bench, notes="focus on new devices"))
    assert body["existing_invariants"][0]["id"] == "no-new-risky-approvals"
    assert body["reviewer_notes"] == "focus on new devices"
    s = body["samples_under_known_good_version"]
    assert 0 < len(s) <= 30 and "decision" in s[0]
    assert not any(k in s[0] for k in ("config", "request", "response"))


def test_too_many_proposals_are_capped(bench):
    out = draft(bench, client=FakeClient([_r(f"r-{i:03d}", "risk_score >= 0") for i in range(20)]), model="m")
    assert len(out["drafts"]) == 8


@pytest.mark.parametrize("client", [
    FakeClient(stop="refusal"), FakeClient(stop="max_tokens"), FakeClient(text="not json"),
    FakeClient(text=json.dumps({"rules": "x"})), FakeClient(text=json.dumps({"other": []})),
])
def test_bad_answers_fail_soft(bench, client):
    out = draft(bench, client=client, model="m")
    assert out["status"] == "unavailable" and out["drafts"] == [] and out["patch"] == ""


def test_disabled_without_a_model(bench, monkeypatch):
    monkeypatch.delenv("KASAUTI_EXPLAIN_MODEL", raising=False)
    assert draft(bench, client=FakeClient())["status"] == "disabled"


def test_api_error_is_unavailable(bench):
    anthropic = pytest.importorskip("anthropic")
    err = anthropic.APIConnectionError(request=SimpleNamespace(method="POST", url="https://x"))
    out = draft(bench, client=FakeClient(raises=err), model="m")
    assert out["status"] == "unavailable" and "APIConnectionError" in out["reason"]


def test_blind_bench_hides_invariants_and_counts_rediscovery_as_new():
    from kasauti.rules.drafter import bench_from_input
    blind = bench_from_input(n1_input(n=300), blind=True)
    assert blind.contract.invariants == [] and json.loads(prompt(blind))["existing_invariants"] == []
    out = draft(blind, client=FakeClient([_r("approve-needs-kyc-and-velocity", REAL)]), model="m")
    caught = out["drafts"][0]["bad"][0]
    assert caught["new_catches"] == caught["catches"] > 0


def test_render_and_cli_without_a_model(bench, capsys, monkeypatch):
    from kasauti.cli import main
    from kasauti.rules.drafter import render
    text = render(draft(bench, client=FakeClient([_r("approve-needs-kyc-and-velocity", REAL),
                                                  _r("never", "decision != APPROVE")]), model="m"))
    assert "[CANDIDATE] approve-needs-kyc-and-velocity" in text and "[REJECTED] never" in text
    assert "Contract snippet for review (not applied)" in text
    monkeypatch.delenv("KASAUTI_EXPLAIN_MODEL", raising=False)
    assert main(["draft-rules", "N1", "--requests", "50"]) == 0
    assert "disabled" in capsys.readouterr().out
