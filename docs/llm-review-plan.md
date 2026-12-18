# Plan: LLM second review after the engine, plus a better summary

**Status** Original proposal. See the [implementation notes](llm-review-implementation.md) for current behavior and verification scope.

## Goal

Every change still goes through the engine first. Then a Claude model on Amazon Bedrock reads the engine's
record and does a **second review**. The engine stays the judge. The model can only make a verdict **stricter**,
never looser:

| Engine verdict | What the LLM review may do | What it may never do |
|---|---|---|
| PASS | Leave it as PASS, or escalate to REVIEW_REQUIRED (a human looks before anything is signed) | Change it to BLOCKED on its own, or remove a PASS condition |
| REVIEW_REQUIRED | Add concerns for the human reviewer | Downgrade to PASS |
| BLOCKED | Add notes to the summary | Unblock, pick a repair, or change the repair |
| INCONCLUSIVE | Add notes | Turn it into PASS |

So the worst a wrong model answer can do is send a safe change to a human. It can never let a harmful change
through. That keeps the pitch honest: "code decides; the LLM can only ask for a human".

The second part is the **summary** (`explain/llm.py`, already built): it gets the same step-by-step
prompting and also shows the review result.

## Where it goes

Current Stage 1 state machine (`packages/infra/template.yaml`): `Verify → Explain → Decide → Attest / NeedsReview / Blocked`.

New order:

```
Verify → Review (new) → Explain → Decide → Attest / NeedsReview / Blocked
```

- `Review` runs a new Lambda, `kasauti.review.llm.review_handler`.
- If the review escalates, it sets `$.verdict = REVIEW_REQUIRED` and keeps the original in `$.engine_verdict`,
  so `Decide` routes to `NeedsReview` and **no attestation is signed**.
- `Catch` on `States.ALL` goes to `Explain` with `$.review_error`: a broken model never blocks or passes anything.
- The review role copies `ExplainRole`, including the `NoDeployNoSign` deny (no `kms:Sign`, no `StartDeployment`).

## Prompting: break it down, make it think step by step (chain of thought)

Tell the model to reason **in steps before it decides**. Do this in two ways at once:

1. **Thinking on.** Call with `thinking: {type: "adaptive"}` and `output_config.effort: "medium"`.
   On Opus 5.5 thinking cannot be turned off anyway; set effort explicitly because its default is `medium`.
2. **Visible steps in the output schema.** The JSON schema has a `steps` array the model must fill **in order**
   before the `decision` field. Each step has to cite record ids. This is the chain of thought we keep and test.

System prompt (draft):

```
You are a second reviewer for a configuration change. Kasauti's engine has already replayed recorded
requests under the current and the proposed configuration and produced the record you are given.
The engine's verdict stands. Your only power is to ask for a human review of a PASS.

Work through these steps in order, one entry in "steps" each, before you decide:
1. Restate the change: which fields changed, from what to what. Cite the record's edit ids.
2. Coverage: which changed fields the replayed traffic did not exercise (record.coverage).
3. For each changed field, what could go wrong that the replay would not show. Cite the field.
4. Check each concern against the record. Drop any concern the record already rules out.
5. Decide: "agree" or "escalate". Escalate only if a concern from step 4 survives and cites a field or
   request id in the record.

Rules:
- Use only facts in the record. Copy numbers exactly; compute nothing new.
- Never call a change safe. Never suggest unblocking or a different repair.
- Plain English, short sentences, no markdown, under 60 words per step.
```

Schema (draft):

```json
{
  "type": "object",
  "properties": {
    "steps": {"type": "array", "items": {
      "type": "object",
      "properties": {"n": {"type": "integer"}, "thinking": {"type": "string"},
                     "cites": {"type": "array", "items": {"type": "string"}}},
      "required": ["n", "thinking", "cites"], "additionalProperties": false}},
    "decision": {"type": "string", "enum": ["agree", "escalate"]},
    "concerns": {"type": "array", "items": {
      "type": "object",
      "properties": {"field": {"type": "string"}, "why": {"type": "string"},
                     "cites": {"type": "array", "items": {"type": "string"}}},
      "required": ["field", "why", "cites"], "additionalProperties": false}}
  },
  "required": ["steps", "decision", "concerns"],
  "additionalProperties": false
}
```

Same change for the **summary**: add a short `steps` array to `explain/llm.py`'s schema (1 what changed,
2 what the replay showed, 3 who is affected, 4 next step) before the final fields, and pass the review
result into the projection so the summary can say "a second reviewer asked for a human because …".

## Guards (code, not prompt)

Reuse the pattern from `explain/llm.py`:

- **Projection only.** The model sees `projection(record)`, never raw requests or secrets.
- **Grounding check.** Every `cites` entry must be an id, field name or request id present in the projection;
  every number must appear in the record (reuse `ungrounded_numbers`). An escalation with an uncited or
  ungrounded concern is **discarded** (status `rejected`) and the engine verdict stands.
- **Escalate-only.** Code, not the model, applies the decision: only `PASS + escalate` changes anything.
- **Fail soft.** Refusal, truncation, timeout, missing model access → status `unavailable`, verdict unchanged.
  Optional strict mode later: `KASAUTI_REVIEW_REQUIRED=1` makes `unavailable` on a PASS escalate too.
- **Label.** Shown as "AI second review, not evidence". Not part of the signed attestation payload, except one
  field: `engine_verdict` vs `final_verdict`, so an auditor can see a model asked for a human.

## Files

| File | Change |
|---|---|
| `packages/engine/kasauti/review/__init__.py`, `review/llm.py` | New: `review(record, client, model)` and `review_handler` (mirror `explain/llm.py`) |
| `packages/engine/kasauti/explain/llm.py` | Add `steps` to schema and prompt; include the review result in `projection` |
| `packages/infra/template.yaml` | `ReviewFunction`, `ReviewRole` (copy of `ExplainRole`), new `Review` state before `Explain` |
| `packages/engine/kasauti/cli.py` | `kasauti review <run>` for local runs with `--model` |
| `packages/engine/tests/unit/test_review.py` | New tests, fake client (below) |
| `README.md`, `docs/claims.md`, `docs/submission.md` | Update "the model has no role in verdicts" to "the model can only escalate a PASS to human review" |
| Dashboard evidence page | Show the review steps and decision next to the summary (Aniket) |

## Tests (fake model client, like `test_explain.py`)

1. PASS + `agree` → PASS, attestation path.
2. PASS + grounded `escalate` → REVIEW_REQUIRED, `engine_verdict` = PASS, no attestation.
3. BLOCKED + `escalate` → still BLOCKED, repair unchanged.
4. REVIEW_REQUIRED/BLOCKED never become PASS whatever the model says.
5. Escalation citing an id not in the record → `rejected`, verdict unchanged.
6. Number not in the record → `rejected`.
7. Refusal, `max_tokens`, API error, no model id → `unavailable`, verdict unchanged.
8. Steps missing or out of order → `rejected`.
9. State machine: `Review` failure goes to `Explain`, never to `Attest` directly with a changed verdict.

## Blockers and honesty

- **Bedrock model access is not enabled on the team account.** Today both the summary and this review would
  return `unavailable`. Enabling it is an account-owner action (Aniket), not something to script.
- Until it runs against the real model, label it "implemented, tested with a fake model client" and do not
  claim any escalation rate. After a real run, report counts as MEASURED on the scenario set
  (e.g. how many PASS runs it escalated), never as accuracy.
- Do not run the playground's public Verify through the model by default: each call costs money. Keep it to
  the Step Functions path, or put it behind the existing playground limits with a daily cap.
