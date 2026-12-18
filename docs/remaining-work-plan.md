# Kasauti second review and dashboard follow-up

**Updated 18 December 2026 · Proposed work**

The next release should let a maintainer publish a completed staging run and see it on the dashboard without rebuilding Next.js. Start by making the review text reliable enough to publish. Keep the engine in control of signing and keep public browsing free of model calls.

## What is already live

- Stage 1 uses Ministral 3B on Bedrock Mantle for review and summary. Only a validated escalation of PASS can change routing. The model cannot sign, pick a repair or unblock a change.
- The [live Evidence page](https://3rckvefrfdnfbuon65dh45c3ea0ubldj.lambda-url.ap-south-1.on.aws/evidence/?run=run_8213a255633d) shows one curated JSON fixture. Visitors can download the record, open a local file and explore a separately labeled escalation example. Refresh fetches the same static export.
- The [recorded staging test](aws-evidence/ministral-stage1-20261218.json) used 60 simulated requests and forced human review. The model agreed. It did **not** demonstrate a model-initiated escalation. Its coverage text made an unsupported claim about rate limits. A separate BLOCKED trial produced an unsupported percentage and the validator rejected it.
- The [rollout report](aws-evidence/dashboard-guard-20261218.md) documents 19 existing failing Guard rules. The dashboard release added none.

## Delivery order

Each row is a proposed pull request. Estimates are engineering time, exclude access approvals and do not include optional work.

| Order | Deliverable | Estimate | Depends on |
| --- | --- | --- | --- |
| 1 | Ground review findings and test routing | 1 day | Existing fixtures |
| 2 | Publish approved demo records safely | 1–2 days | 1 |
| 3 | Serve and browse multiple published runs | 1–2 days | 2 |
| 4 | Verify staging behavior and monitor cost | 0.5–1 day | 1–3 |
| Parallel | Triage Guard findings and replace root-based deployment | Separate estimate after triage | Start before expanding AWS permissions |

### 1. Ground findings and test the actual decision path

- [ ] In [review/llm.py](../packages/engine/kasauti/review/llm.py), constrain coverage and numeric claims to facts produced by [verify/evidence.py](../packages/engine/kasauti/verify/evidence.py). Generate the displayed coverage sentence in code. Distinguish unknown, exercised and unexercised. Class totals cannot establish field reads.
- [ ] Validate that citations support their particular edit or reason. Require a concrete unresolved concern for escalation. Keep uncertain interpretation visibly advisory. Never display a discarded response. Preserve original evidence files, including the known limitation.
- [ ] Align local validation with the response schema, including the maximum citation count and allowed decisions on non-PASS runs. Require the same verdict transitions in the [dashboard parser](../apps/kasauti/dashboard/features/evidence/review-record.ts). Check contradictory signing metadata and missing summaries.
- [ ] Extend [review tests](../packages/engine/tests/unit/test_review.py) with the rate-limit and percentage regressions, a real edit with empty reasons, out-of-order steps, partial evidence, a late timeout and an Explain failure after escalation. Exercise branching with stubbed tasks and count signer calls.

**Done when** an invented rate-limit statement cannot reach the UI as evidence, an invalid concern leaves PASS unchanged, and a validated PASS escalation ends at NeedsReview with zero signer calls even when Explain fails.

### 2. Publish only approved staging records

- [ ] Define a versioned public record and index. Keep public ID, timestamp, environment, model, engine and final verdicts, review and summary statuses, validated findings, signing state, simulated traffic label and known limitations. Use an explicit allowlist for nested fields and check model prose for sensitive content. Reject a malformed or oversized item before writing anything.
- [ ] Add a publisher under `packages/engine/kasauti/aws/` and a dedicated role in [template.yaml](../packages/infra/template.yaml). Start with a maintainer-only publish command accepting the approved staging execution ID. Check the expected stack, workflow, environment and terminal state server-side. Never trust approval flags in public request bodies.
- [ ] Join the workflow output with `RUN#<id> / META` and `RUN#<id> / REVIEW`. Verify matching IDs and verdicts. The review item is written before the summary and signing steps finish. Use the terminal result for signing status. Withhold incomplete, failed or ambiguous records until reviewed. Do not infer a signature from PASS.
- [ ] Store the sanitized artifact in a private published prefix and update the index last. Use conditional writes to avoid losing concurrent publications. Replaying an event must produce one entry. Add unpublish and cache invalidation. Deny public reads of withdrawn records even by direct URL.
- [ ] Once the manual flow is verified, optionally automate it for an explicitly approved set of staging scenarios. Keep production and raw execution histories private.

**Done when** duplicate publications are harmless, a failed write cannot create a broken link, and tests with sentinel secrets, unapproved IDs, raw requests and account identifiers prove the public output excludes them.

### 3. Connect the static Next.js site to the feed

- [ ] Add same-origin `GET /api/reviews/` and `GET /api/reviews/<public-id>/` in [site.py](../packages/engine/kasauti/playground/site.py). Give the public role read access only to published artifacts. No arbitrary run-table lookup, execution permissions or inference permissions. Add matching local routing in [next.config.ts](../apps/kasauti/next.config.ts) and the playground dev server.
- [ ] Return a newest-first bounded list with a cursor. Reject malformed IDs and return 404 for absent or withdrawn records. Keep list cache lifetimes short and invalidate on withdrawal. Never substitute a different run after a deep-link failure.
- [ ] Replace the single hard-coded entry in [review-record.ts](../apps/kasauti/dashboard/features/evidence/review-record.ts) with validated list and detail responses. Derive the [overview card](../apps/kasauti/dashboard/features/evidence/review-card.tsx), desktop navigation and mobile selector from the same index. Remove fixture-specific requirements for forced review and no signature from the generic parser.
- [ ] Keep a labeled static fallback for a feed outage. Preserve local imports, scenario links and the simulated example. Show loading, empty, stale and retry states. Prevent late responses from replacing a newer selection. Refresh must never invoke Bedrock.

**Done when** two distinct staging runs appear without rebuilding the site, the selected run survives reload and browser history, the layout works at 375 pixels, and unpublished IDs and local files stay private.

### 4. Prove the release and control spend

- [ ] Use isolated staging data for agree, escalate, rejected, unavailable, BLOCKED and INCONCLUSIVE cases. Use a controlled model stub for deterministic routing tests. Record a live PASS escalation only if observed. Separate forced, simulated and model-initiated outcomes in reports.
- [ ] Track counts by engine verdict, review decision, rejection reason, timeouts and final route. Report latency and input/output tokens for both calls, including rejected responses when usage is available. Keep logs free of raw prompts and model prose. Escalation frequency is not an accuracy score.
- [ ] Confirm the configured model and current account pricing before estimating spend. Agree on an alert threshold and test disabling review separately from summary. Keep public Verify model-free. Any future paid playground action requires a separate design for explicit consent, per-session limits, deduplication and a daily cap.
- [ ] Publish a sanitized test record and check the live site in Chromium, including keyboard tabs, downloaded JSON equality, offline fallback and zero inference or upload requests while browsing.

**Rollback** Disable publication first, restore the previous index or withdraw the affected artifact, and switch the dashboard back to the curated fixture. Clear `ReviewModel` to disable inference for second review. Clear `ExplainModel` independently if needed. Verify that existing engine routes still work.

## Infrastructure follow-up

Use the [Guard report](aws-evidence/dashboard-guard-20261218.md) as the checklist. First move routine deployments to a scoped team role and review wildcard grants, public Lambda permissions and S3 transport policy. Then assess recovery, encryption, signing-key rollover, retention and logging against actual requirements and cost. Record why any intentional exception is retained. Use separate infrastructure changes with a change-set review and rerun Guard against both baseline and candidate. Avoid changing public access or key trust as a side effect of a UI release.

## Checks before merging

Run from the repository root with the engine environment installed.

```sh
bun run check
bun test apps/kasauti/scripts/tools.test.js apps/kasauti/scripts/reviews.test.js
bun run build
git diff --check
```

Add the publisher, authorization and feed tests to CI as each feature lands. Compare the exported fixture with its sanitized source. Collect the staging run ID, terminal route, signing result and browser checks in the release notes. Do not publish credential files, raw Guard reports or unredacted execution exports.
