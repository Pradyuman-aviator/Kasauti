# Show the Bedrock second review in Kasauti

**Status** Phase 1 deployed and verified in the [live dashboard](https://3rckvefrfdnfbuon65dh45c3ea0ubldj.lambda-url.ap-south-1.on.aws/evidence/?run=run_8213a255633d). See the [rollout checks and Guard findings](aws-evidence/dashboard-guard-20261218.md). Open **Dashboard → Inspect AWS review** or `/evidence/?run=run_8213a255633d`. The [published fixture](../apps/kasauti/public/data/reviews/run_8213a255633d.json) matches the [sanitized staging export](aws-evidence/ministral-stage1-20261218.json). The [record parser](../apps/kasauti/dashboard/features/evidence/review-record.ts) holds the public index, and [CI tests](../apps/kasauti/scripts/reviews.test.js) check freshness and verdict handling. Phase 2 remains proposed.

## What users should see

A visitor opens **Dashboard → Inspect AWS review** and sees who requested human review, whether the model agreed, and whether signing occurred. No file selection or AWS login is needed to inspect a published run.

Use this as the first screen on `/evidence/?run=run_8213a255633d`. The contents below reflect the recorded run on 18 December 2026.

```text
Recorded AWS run  ·  Staging  ·  Simulated traffic  ·  60 requests
Human review required                                    No attestation issued

Engine                   AI second review                 Final verdict
Review required     →     Agreed                     →     Review required
                          Ministral 3B · Bedrock

The staging test forced human review. The model agreed with that decision.
Next step   Obtain human approval before signing.

[Summary]   [Review findings]   [Run details]
```

- **Summary** opens first. Show change, replay, affected requests and next action from the same run. Preserve “unknown” when evidence is missing. Display the action once.
- **Review findings** shows cited concerns first, then the four findings. Mark AI prose as advisory. For this run, the model's rate-limit claim lacks supporting evidence. Surface the recorded limitation beside coverage. Keep the unsupported sentence out of the overview and summary.
- **Run details** shows run ID, source, model ID, date, token counts when present, and a download of the sanitized record. Link citations only when the corresponding fact is in this run. Otherwise show the ID as plain text.
- Keep the simulated PASS escalation behind **Explore an escalation example**. Its heading must say “Simulated example”. The staging test did not demonstrate an AI-triggered escalation.

## Where it belongs

| Surface | Change |
| --- | --- |
| [Overview](../apps/kasauti/dashboard/pages/overview.tsx) | Place a compact **Recorded AWS review** card below the featured N1 card. Show the final verdict, who requested review, model and **Inspect AWS review** link. Keep the N1 result independent. |
| [Evidence](../apps/kasauti/dashboard/pages/evidence.tsx) | Add **AWS reviews** to the existing scenario navigation and mobile selector. A selected run replaces the scenario detail. Keep **Open local JSON** as a secondary action. |
| [AWS evidence](../apps/kasauti/dashboard/pages/aws-evidence.tsx) | Add a separate 18 December entry linking to the same detail. Preserve the 17 December deployment timeline and its pinned sources. |
| [Playground](../apps/kasauti/dashboard/features/playground/playground.tsx) | After a result, offer **See a recorded AWS review** with a separate-run label. Never present the archived model result as analysis of the visitor's edits. |
| [Signature verifier](../apps/kasauti/dashboard/features/verify/verifier.tsx) | Leave the independent signature check unchanged. AI prose is outside the signed evidence. |

## Phase 1 · Publish the existing run today

**Estimate** 3–5 engineering hours, including browser tests.

1. **Publish one reviewed fixture.** Add an explicit allowlisted export from the staging JSON to `apps/kasauti/public/data/reviews/run_8213a255633d.json`. Include display metadata for the date, region and staging context. Retain `smoke_test` and the known limitation. Add a small index with the public ID and display metadata. Use a committed export plus a freshness test so Turbo builds see changes. Never copy the whole AWS evidence directory, raw execution input, credentials, account details or full configuration.
2. **Extract the existing parser.** Move `parseRun` into `dashboard/features/evidence/review-record.ts`. Normalize CLI, Step Functions and published records. Retain run ID, engine and final verdicts, review status, decision, model, findings, concerns, usage, explanation status, summary and provenance. Keep review and explanation failures independent. The current viewer drops several of these fields.
3. **Build one reusable detail component.** Refactor `review-viewer.tsx` into a run detail view and a local importer. Reuse the dashboard's `Card`, `VerdictBadge`, `SourceLink` and tabs. Stack the decision sequence vertically on mobile. Support keyboard navigation, visible focus and wrapping IDs. Render strings as text. Validate shape, lengths and allowed transitions before rendering.
4. **Wire navigation.** Add `reviewFor(runId)` to [routes.ts](../apps/kasauti/lib/routes.ts). Look up IDs in the published index. Choose exactly one of `run` or `scenario` when changing selection. Preserve existing N1, N2 and S6 links. Show a clear error for an unknown run. Never silently substitute a sample. Local imports stay in browser memory and cannot override publication labels.
5. **Load records independently.** Extend [the evidence loader](../apps/kasauti/dashboard/features/evidence/load-evidence.ts) with a separate review fetch. An unavailable review must leave the original scenarios usable. Refresh reads published data only. It never invokes a model.

### Decisions the UI must preserve

| Record | Display |
| --- | --- |
| PASS → REVIEW_REQUIRED with accepted escalation | “AI requested human review.” Show the supported concerns and signing hold. |
| REVIEW_REQUIRED → REVIEW_REQUIRED | “Engine required human review.” For the staging fixture, explain that the test forced it. |
| PASS → PASS, BLOCKED → BLOCKED, INCONCLUSIVE → INCONCLUSIVE | Show the engine outcome unchanged and the actual review result. Never describe PASS as a safety guarantee. |
| Rejected, unavailable or missing review | Explain the status separately. Hide rejected model text. Continue showing engine evidence and any valid summary. |
| Missing summary | Keep the verdict, review and next step visible. |
| Missing signing metadata | Show “Signing status unknown”. Use “No attestation issued” only when recorded. |
| Inconsistent verdict pair, malformed import or mismatched ID | Show an error. Do not display a synthesized verdict or switch to the demo. |

## Phase 2 · Automatically show newly published runs

**Estimate** 1–2 additional engineering days for a public, curated feed. Private access requires a separate authentication design.

The [Next.js production build](../apps/kasauti/next.config.ts) is a static export served by the [public site Lambda](../packages/engine/kasauti/playground/site.py). Use the existing same-origin Lambda routing for dynamic reads. A production Next.js API route would require changing the hosting model.

1. Add a publication task for explicitly approved demo runs after workflow completion. Join DynamoDB `RUN#<id> / META` and `RUN#<id> / REVIEW` with the terminal execution result. Parse serialized JSON fields. Use the applied decision and recorded signing status. Do not infer completion from a review write, which happens before Explain finishes. Handle failed INCONCLUSIVE executions separately.
2. Validate and redact the public projection. Write versioned JSON to a dedicated published prefix, then update the index. Keep raw run records private. Give the site read access only to the published prefix. Never expose a general DynamoDB lookup or use a run ID as authorization.
3. Add `GET /api/reviews/` and `GET /api/reviews/<public-id>/` in the site Lambda with bounded pagination and 404 for unpublished IDs. Add matching local development routing. Share the Phase 1 schema and components. Cache immutable records and revalidate the index on refresh. Label fallback recordings with their date if the feed is offline.
4. Keep public Verify free of Bedrock calls. If interactive review of a visitor's own change becomes a requirement, scope it separately with explicit opt-in, server-side projection, deduplication, per-session limits, a daily spending cap and a kill switch.

## Acceptance and release

- Open the dashboard and reach the recorded review in one click. Reload its deep link, navigate back, and switch between it and the three existing scenarios. Check desktop and a 375-pixel viewport.
- Test the staging fixture, simulated escalation, rejected review, summary outage, invalid file, stale fetch, unknown ID and missing signing metadata. Confirm the unsupported coverage statement cannot appear as a measured fact.
- Run `bun run --cwd apps/kasauti lint`, the new parser and fixture tests, `bun test apps/kasauti/scripts/tools.test.js` and `bun run build`. Verify the exported Evidence route and JSON exist in the Lambda bundle.
- Inspect browser requests. Viewing, refreshing, opening a file and switching scenarios must produce zero inference calls and no upload of local records.
- Release Phase 1 independently. Add the feed when the team needs new approved runs to appear without rebuilding the site.
