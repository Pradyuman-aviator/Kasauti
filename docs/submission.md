# Kasauti: submission writeup (draft)

> Draft for the WeMakeDevs Winter Hacks 2026 form. Fill the `TODO` items before Sun 20 Dec 20:00 IST.

**Links**
- Repo: https://github.com/Pradyuman-aviator/Kasauti
- Live site (dashboard, playground, verifier): https://3rckvefrfdnfbuon65dh45c3ea0ubldj.lambda-url.ap-south-1.on.aws/
- Video (under 3 min): TODO YouTube link
- Team: Pradyuman (`Pradyuman-aviator`), Aniket (`aniketchauhan18`)

## One line

Kasauti tests what a configuration change will *do* before it reaches production, proposes the smallest correction when it fails, signs the evidence with KMS, and makes AWS AppConfig refuse any deployment that lacks it.

## The problem

Configuration changes cause a large share of serious outages, and more and more of them are written by generators and AI agents. Schema validation checks that a config is well formed, not what it does. Alarm-based rollback acts only after users are already affected. Nothing in between asks: *if this exact config had been live yesterday, what would have changed?*

## What we built

1. **Verify (Step Functions).** Replays recorded requests under the old and the new config and compares decisions, fees, writes and side effects against contracts that humans own. It also covers sequences, fault plans, mixed code versions, generated counterexamples and scope.
2. **Repair.** When a change is blocked, Kasauti finds the interacting edits (ddmin) and the smallest set to revert (minimum-weight hitting set). It re-verifies every option before showing it.
3. **Attest.** A passing change gets an in-toto statement in a DSSE envelope, signed by KMS (ECDSA P-256). Anyone can verify it offline, or in the browser on our verify page.
4. **Enforce.** A deployment broker is the only role allowed to call `StartDeployment`. An AppConfig `PRE_START_DEPLOYMENT` extension re-checks the attestation and the broker's intent, and fails closed.

## Flagship result (SIMULATED traffic, MEASURED outcome)

A generator's 154-edit refresh of a payment risk config contains two edits that interact (`velocity_limit_per_hour 6→0` and `fallback step_up→inherit`). Together they approve risky payments from new devices.

- Kasauti blocks the change on 37 of 2,000 replayed payments (DECLINE→APPROVE).
- Kasauti finds the two interacting edits and re-verifies each repair: reverting both keeps 152 of 154 and passes; reverting only one keeps 153 of 154 and goes to a human, because the velocity edit was never declared.

## Proven on real AWS (ap-south-1)

All five steps below ran against real AppConfig, Step Functions, KMS and Lambda. The evidence is in `docs/aws-evidence/`.

| Step | Result |
|---|---|
| Baseline | Verified, signed, deployed through the broker, accepted by Stage 2 |
| 154-edit change | BLOCKED |
| Repair | PASS, deployed |
| Tampered direct deploy | Refused, AppConfig failed closed |
| `AllAtOnce` rollout | Refused by the broker |

## Benchmark (local, SIMULATED traffic, MEASURED outcomes)

The benchmark uses 140 generated mutations with ground truth from a separate 3,000-request replay.

| Gate | Harmful blocked | Harmless blocked |
|---|---|---|
| Kasauti | 42/42 | 8/98 |
| JSON Schema | 10/42 | 20/98 |
| Unit tests written from the spec | 20/42 | 20/98 |
| Historical invariants | 42/42 | 28/98 |

With alarm-based rollback alone, 1,312 wrong decisions reached users in the modelled rollout (SIMULATED).

## Stress tested (MEASURED on SIMULATED traffic)

Ground truth for these suites comes from an independent business-rule oracle, not from Kasauti's contracts.

- **1,000 fresh generated scenarios** (made after every fix, never used for tuning):
  - 531 of 532 harmful changes stopped, 1 missed;
  - 75 of 468 harmless changes wrongly blocked;
  - 0 engine crashes.
- **106 attacks on the gate:** forged signatures, replayed intents, races and storage tampering. All 106 handled, with 0 wrongly allowed.
- **What the stress suites found:** 13 engine and 30 gate failure paths, all fixed with regression tests. Before the fixes they included 5 attacks the gate wrongly allowed and an empty-corpus PASS.

The main cost is false blocks (16%). Most of them come from deliberate policy: any undeclared price change needs a declared intent.

Held-out results, written after the rules freeze by people who did not write the rules: TODO (see `docs/heldout.md`; misses are reported first).

## Limits we publish

- Traffic is SIMULATED, from a demo payments service. We have no production users.
- The benchmark oracle uses the same invariants as the contracts, so it measures replay coverage and decision logic, not whether a contract is right. The stress suites use an independent oracle to cover that gap.
- The repair guarantee is "minimum among repairs consistent with the failures found", not a global optimum.
- Kasauti is only as good as the recorded traffic and the contracts. A behaviour nobody recorded or wrote down can still slip through.

## AWS services used

AppConfig (environments, profiles, deployment strategies, `PRE_START_DEPLOYMENT` extension), Step Functions, Lambda (including Function URLs for the broker and the public site), KMS (asymmetric signing), DynamoDB (locks, intents, action states), S3 (evidence), EventBridge Scheduler (reconciler), IAM (broker-only deploy policy), CloudFormation, Amazon Bedrock (Ministral 3B, optional second review and summaries).

## AI tools used

- **Claude Code (Anthropic, Claude Opus):** design review, most of the engine, the AWS stack, tests, and reviewing and merging PRs.
- **OpenAI Codex:** the static evidence dashboard.
- **Google Gemini:** the attestation verify page.
- TODO: add or remove tools so the list matches what the team actually used.

The verdicts are deterministic: no language model makes or influences a block/pass decision.

An optional Ministral 3B review can request human approval for a PASS. Code validates the response and its citations before changing the route. An escalation ends at NeedsReview without automatic signing. Other verdicts and repairs stay unchanged. We tested the routing locally with a fake client and ran live Bedrock inference on simulated traffic.

Inside the product, Ministral on Amazon Bedrock selects measured facts for an optional plain-English summary of a verdict for reviewers. It is labelled "AI summary, not evidence". It sees only the evidence record. Any summary that contains a number not in the record is discarded. A failure leaves the verdict untouched.

Claude on Bedrock can also draft candidate contract rules (`kasauti draft-rules`). Each draft is replayed against recorded traffic. It is rejected if any known-good version breaks it, and otherwise scored on how many requests of known-bad versions it catches. A draft never blocks anything by itself: a person must add it to the contract.
