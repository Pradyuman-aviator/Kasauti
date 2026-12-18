# Kasauti README enhancement plan

A first-time evaluator should be able to explain the failure, reproduce it locally, and inspect the evidence behind the deployment claim. A contributor should also be able to find the right app and test commands.

## 1. Put the decision first

The [root README](../README.md) already has a compelling example. Its setup instructions start at line 125, after the status and benchmark tables. Move the local demo directly below the opening. Keep the name, meaning, event credit and a descriptive playground link. Move the raw API endpoint to the playground details.

Suggested opening

> **Kasauti replays requests against a proposed configuration change and blocks deployment when the results violate a contract.** In the simulated Chillar Pay demo, every request returned HTTP 200, yet 37 of 2,000 decisions changed from decline to approve. Kasauti traced the failure to two interacting edits. Reverting both kept 152 of 154 edits and passed replay.

Follow with **Try the playground**, **Run locally** and **Inspect AWS evidence**. Label simulated traffic and the playground’s separate signing key beside the link.

## 2. Give readers one reproducible path

Show prerequisites and these commands from the repository root. Verify setup in a fresh checkout before publishing.

```bash
bun install
bun run setup
bun run kasauti demo N1
```

Explain that BLOCKED is the expected result. Use the current N1 fixture for these outcomes.

| Change | Verdict | Reason |
| --- | --- | --- |
| Apply all 154 edits | BLOCKED | 37 new risky approvals violate the contract |
| Revert both edits | PASS | Replay accepts the remaining 152 edits |
| Revert only fallback | REVIEW_REQUIRED | The velocity edit is outside IA-12 |
| Revert the velocity limit edit instead | REVIEW_REQUIRED | An intended change affecting 185 decisions still needs independent authorization |

Label abbreviated terminal output as an excerpt. Keep the repair guarantee scoped to failures found. Start a separate section for the AWS deployment run so readers know where the local demo ends.

## 3. Organize the remaining sections by reader question

| Order | Reader question | Planned change |
| --- | --- | --- |
| 1 | How does enforcement work? | Replace the wide text diagram with a narrow GitHub Mermaid flow. Branch on BLOCKED, REVIEW_REQUIRED and PASS. Only PASS proceeds to signing, broker checks and the AppConfig extension. Loop repair back to verification. |
| 2 | What was tested? | Link the [AWS probes](aws-evidence/iam-and-extension-probes-20261217.md), [development benchmark](bench.md) and [stress results](stress.md) separately. Identify simulated inputs, measured outcomes and modeled rollout estimates beside each number. Include misses and limitations. |
| 3 | What can I try next? | Group demos by goal. Put the full scenario list and AWS service inventory in expandable sections. Link the [deployment guide](../packages/infra/README.md) and flag AWS prerequisites. |
| 4 | What is supported? | Keep the Status heading and table in the README because the [docs index](README.md) points readers there. Collapse the table and keep the limits on coverage and advisory AI visible. |
| 5 | Where do I contribute? | Document both [Next.js](../apps/kasauti/package.json) and [Vite](../apps/web/package.json). Verify launch commands and ports for each. Retain engine, infra, contributing and AI disclosure links. Resolve the unlinked design document reference. |

## 4. Run the editing prompts in sequence

Use each output as input to the next prompt. Request concise findings and source references at every step.

1. **Audit.** “Compare README.md with package scripts, N1 output, docs/claims.md and the linked evidence. Return a table of claims, source paths, discrepancies and proposed corrections. Mark anything unverified.”
2. **Outline.** “Using the audit and section order above, assign each existing section a destination. Identify what to keep visible, collapse or link. Preserve status anchors, limitations and credits.”
3. **Draft.** “Use the approved facts and outline to draft the root README in GitHub Markdown. Lead with the N1 result and local commands. Separate local replay from AWS enforcement. Cite evidence next to each metric. Flag unresolved claims outside the draft.”
4. **Review.** “Read the draft as a first-time evaluator and then as a contributor. Can each reader find the right command, interpret the verdict and verify the claim? Report specific gaps with proposed edits.”
5. **Verify.** “Apply supported corrections. Check the list below and return the README diff, checks performed and any remaining uncertainties.”

## Publication checklist

- [ ] The opening and local demo appear before any long table.
- [ ] Fresh setup and N1 reproduce the three verdicts. The quickstart requires no AWS deployment.
- [ ] Both app commands and their URLs match observed startup output.
- [ ] Every metric matches its [claim record](claims.md) or linked artifact. No simulated outcome is presented as production traffic.
- [ ] Relative links, section anchors and the public playground work. GitHub renders the diagram and expandable sections legibly on narrow screens.
- [ ] The final diff preserves disclosures, the status reference and existing contributor guidance.
