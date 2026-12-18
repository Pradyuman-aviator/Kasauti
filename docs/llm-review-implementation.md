# Implementation plan for a second review and clearer summaries

**Status** Implemented with Ministral 3B via Amazon Bedrock Mantle. Tested with fake clients and live synthetic replays. The original milestones below describe the proposal. The deployed design selects supported summary statements and generates the verdict and next action in code. This document preserves the build sequence for the [original proposal](llm-review-plan.md).

**Implementation notes** The dashboard opens local CLI and AWS verification exports alongside a separate simulated example. Historical fixtures are unchanged. Review has read-only run access. Explain writes the applied verdicts and validated review to a separate REVIEW item before summarizing. See the [run instructions](../README.md#try-a-second-review).

**First milestone** Demonstrate a PASS reaching human review on a cited concern with a fake client. Repeat with an invented citation and show that the original PASS stands. Both cases must work offline before adding AWS integration.

## Decision contract

Verify owns the engine verdict, including static checks and mined findings. Preserve it as `engine_verdict`. The workflow's existing `verdict` is the final routing decision. Expose that value as `final_verdict` in audit and display data. Only trusted code can apply a transition.

| Engine verdict | Accepted, grounded escalation | Any other result |
| --- | --- | --- |
| PASS | REVIEW_REQUIRED → NeedsReview, zero signatures | PASS → Attest |
| REVIEW_REQUIRED | Keep concerns for the reviewer | NeedsReview |
| BLOCKED | Keep notes only | Same blocked path |
| INCONCLUSIVE | Keep notes only | Existing Inconclusive failure |

Static blocks still skip Repair. Other blocks still run Repair. Explain never changes routing. A model outage leaves PASS eligible for signing under the requested fail-soft policy. Defer strict mode, new approval flows and public playground calls.

## 1. Make PASS reviewable

**Files** [verify/engine.py](../packages/engine/kasauti/verify/engine.py), [diff/units.py](../packages/engine/kasauti/diff/units.py), [aws/handlers.py](../packages/engine/kasauti/aws/handlers.py), [explain/llm.py](../packages/engine/kasauti/explain/llm.py).

- Today `_record()` stores request totals by class. A PASS can have no reasons, no edit IDs and no field-read evidence. Capture a bounded list of changed fields while baseline and candidate are available. Reuse escaped change-unit IDs and edit kinds. Include before/after values only for explicitly approved scalar fields. Omit sensitive paths, raw subtrees and request bodies.
- Reuse existing read tracking where it actually ran. Record field coverage as exercised, unexercised or unknown. Preserve scoped exceptions. Never infer reads from traffic counts or run extra replay solely for the model. Static blocks and legacy records can lack edits.
- Build one shared, nested allowlist for both model inputs. Include safe reason IDs, field paths, request example IDs, coverage facts and known limitations. Audit existing free text and nested values before forwarding them. Mark partial data. Build the citation index from the exact projected input after filtering and truncation.
- Add fixtures for a PASS with empty reasons, a scoped change, an escaped path, a static block, an old record and a secret sentinel. Assert neither model receives the sentinel. Compare engine verdicts and repairs before and after enrichment.

## 2. Build and test the reviewer locally

**Files** New `packages/engine/kasauti/review/{__init__,llm}.py`, [cli.py](../packages/engine/kasauti/cli.py) and new `packages/engine/tests/unit/test_review.py`.

1. Implement `review(record, client=None, model=None)` as an advisory result and a pure `apply_review(engine_verdict, validated_review)` for the transition table. Never merge model keys into workflow state. Keep the source record immutable.
2. Reuse the Bedrock client factory and endpoint selection. Give Review an independent `KASAUTI_REVIEW_MODEL` setting. Test the proposed adaptive thinking and medium effort options against the selected endpoint before rollout. Parse only the structured answer.
3. Request four ordered, concise findings about the change, coverage, possible impact and supporting or contradicting evidence. Each has a named topic, text and citations. Keep the decision separate. Store observable findings and short reasons only. Treat record strings as untrusted data. For missing facts, allow an explicit unknown with no unsupported claim.
4. Validate locally, including nested types, exact keys, ordered topics, allowed decisions, text lengths, list sizes and every citation. Require at least one surviving concern for escalation. Each concern must identify a projected changed field and cite that field or a linked request. Reject the whole escalation if any concern fails. A valid ID alone cannot establish that a claim is true.
5. Apply `ungrounded_numbers` to all prose against the serialized projection. Exclude schema metadata and validate IDs separately. Test signs, decimals and invented percentages. Strengthen the shared helper if normalization lets changed values through.
6. Return label, model, status, safe reason code and optional usage. Only `ok` carries validated findings, decision and concerns. Use `rejected` for invalid structure or grounding and `unavailable` for missing model, missing SDK, refusal, truncation, transport or access failure. Preserve Explain's existing `disabled` behavior. Never persist raw rejected output.
7. Add `kasauti review <run.json> [--model ID] [--json]`. Accept a record or the `verify` wrapper produced by ordinary demo scenarios. Report both verdicts and status. Reject unsupported input clearly. No signing, deployment or source file edits.

**Exit test** Parameterize all four verdicts across agree, valid escalation, rejected and unavailable. Include empty concerns, unrelated valid IDs, fabricated numbers, reordered findings, malformed JSON, injected instructions and a timeout. Verify repairs and input records are unchanged.

## 3. Wire Stage 1 and preserve the audit trail

**Files** [template.yaml](../packages/infra/template.yaml), [aws/handlers.py](../packages/engine/kasauti/aws/handlers.py), [aws/adapters.py](../packages/engine/kasauti/aws/adapters.py), `review/llm.py`.

- Have Verify set both verdict fields from its computed result and clear caller-supplied review data. Add ReviewFunction, ReviewRole, model parameter defaulting to empty, SDK layer and state-machine invoke permission. Restrict access to run data and Bedrock. Keep the explicit `NoDeployNoSign` deny. Bound client retries within the Lambda and task timeouts.
- Read the stored record consistently by run ID. Return a small validated result under `$.review` using ResultSelector and ResultPath. Keep the original event intact. A Choice checks PASS, ok and escalate together. Only its matching branch writes REVIEW_REQUIRED to `$.verdict` with a Pass state. All branches continue to Explain.
- Catch Review task errors at `$.review_error` and continue to Explain with the original verdict. Never route from a model task straight to Attest. Preserve Explain's catch to Decide. Verify that Explain failure after escalation still ends at NeedsReview.
- Record the applied result **after** routing is resolved. Use workflow execution history as the source for the applied transition and persist a bounded audit annotation keyed by run ID before calling the summary model in Explain. Persist both verdicts, review status, cited findings and model ID. Keep this separate from the original record. A late Review response after timeout must never mark a run escalated. On annotation failure retain workflow history and emit a diagnostic. Make retries idempotent.
- Check storage limits. `put_run()` currently slices serialized JSON at 350,000 characters. Bound optional evidence before serialization, preserve valid JSON and test oversized records. Keep large annotations in separate run items if needed. Limit workflow payloads and log only operational metadata.
- Keep signed `verificationResult` equal to the final authorized verdict. Add engine and final verdicts to signed `evidence` alongside the run ID for newly issued attestations. Test existing signatures for compatibility. An escalated run has **no immediate attestation**. Its audit record must show the transition independently of any later human approval. Never sign AI prose.

**Exit test** Exercise the actual state definition with stubbed tasks. Assert signer call counts, preserved deployment inputs, both BLOCKED branches, INCONCLUSIVE, timeout followed by late completion, and both model tasks failing. Check IAM denies and validate the SAM template.

## 4. Improve Explain and display the review

- In [explain/llm.py](../packages/engine/kasauti/explain/llm.py), overlay the trusted workflow verdict on the stored engine record. Project both verdicts and only accepted review details. Keep advisory concerns distinct from measured facts. Add four ordered summary sections covering edits, replay results, affected classes and next action. Retain existing summary fields for consumers. Validate sections and numbers in [test_explain.py](../packages/engine/tests/unit/test_explain.py).
- Derive the escalation banner directly from the transition so it survives summary failure. Explain runs before Repair, so it must never claim a repair has already succeeded. Show the existing evidence when either model is unavailable.
- The [Evidence loader](../apps/kasauti/dashboard/features/evidence/load-evidence.ts) fetches N1, N2 and S6 fixtures. Extend [dashboard exports](../packages/engine/demo/export_dashboard.py), [types](../apps/kasauti/types.ts) and [gate details](../apps/kasauti/dashboard/features/evidence/gate-details.tsx) with optional review and summary data. Add a clearly labelled simulated PASS escalation example without changing historical outcomes. Live run retrieval is a separate integration.
- Show engine → final verdict, applied decision, cited concerns and summary under separate AI labels, including “AI second review, not evidence”. Test older fixtures, a rejected review, missing summary, long paths and mobile layout. Refreshing Evidence and public Verify must make zero model calls.

## 5. Release and measure

| Milestone | Estimated engineering time | Evidence to close |
| --- | --- | --- |
| Projection, reviewer and CLI | 1 day | Offline decision matrix and redaction tests pass |
| Workflow, persistence and signing | 1 day | Routing tests, SAM validation and signature regression tests pass |
| Summary, dashboard and documentation | 0.5–1 day | Engine suite, dashboard type check and fixture walkthrough pass |

Estimates exclude account access and live validation. The original one-day target fits the offline milestone.

1. From `packages/engine`, run `python -m pytest tests/unit/test_review.py tests/unit/test_explain.py tests/unit/test_attest.py`, then the full suite. Run `sam validate --lint --template-file packages/infra/template.yaml` from the root and `bun run lint` from `apps/kasauti`.
2. Keep Review off by default. Once the account owner confirms access, test the selected model and endpoint in an isolated stack on fixed scenarios. Confirm actual output shape, timeouts, cost and routing before enabling the intended Stage 1 stack. Clear the review model parameter to roll back independently of summaries.
3. Update [README](../README.md), [claims](claims.md), [submission](submission.md) and [infra notes](../packages/infra/README.md) when behavior ships. Preserve historical measurements. Distinguish fake-client tests from live runs. Report scenario counts by engine verdict, accepted escalation, rejection and unavailable status, with latency and token usage. Escalation frequency does not measure accuracy.
