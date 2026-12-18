# Kasauti (कसौटी)

**Kasauti replays requests against a proposed configuration change and blocks AWS AppConfig deployments that violate a contract.** In the simulated Chillar Pay demo, every request returned HTTP 200. Yet 37 of 2,000 payment decisions changed from decline to approve. Kasauti traced the failures to two interacting edits. Reverting both kept 152 of 154 edits and passed replay.

[Try the playground](https://3rckvefrfdnfbuon65dh45c3ea0ubldj.lambda-url.ap-south-1.on.aws/) · [Run locally](#run-locally) · [Inspect AWS evidence](#aws-deployment-evidence) · [View benchmarks](#benchmarks) · [Status](#status)

The rate-limited playground runs the engine on AWS Lambda with simulated traffic. Its separate signing key is never trusted by the deployment gate. [Browse API presets](https://3rckvefrfdnfbuon65dh45c3ea0ubldj.lambda-url.ap-south-1.on.aws/api/playground/presets).

A *kasauti* is a touchstone used to test gold. Built for WeMakeDevs Winter Hacks, 17–20 December 2026.

## Run locally

From the repository root, use [Bun](https://bun.sh) (pinned to 1.4.5), Node.js and Python 3.10+ with virtual environment support. This demo needs no AWS credentials.

```bash
bun install
bun run setup
bun run kasauti demo N1
```

**Expect `BLOCKED`.** The proposed refresh passes JSON Schema validation. But setting `velocity_limit_per_hour` from `6` to `0` removes the limit, and changing `fallback` from `step_up` to `inherit` selects the merchant default of `APPROVE`. Together they allow risky payments from new devices.

| Configuration | Replay verdict | What happened |
|---|---|---|
| All 154 edits | `BLOCKED` | 37 requests violated `no-new-risky-approvals`. |
| Revert both edits | `PASS` | The other 152 edits passed verification. |
| Revert only `fallback` | `REVIEW_REQUIRED` | The remaining velocity edit falls outside IA-12. |
| Revert only `velocity_limit_per_hour` | `REVIEW_REQUIRED` | 185 decisions changed from step-up to approve. This intended change needs independent authorization. |

Each single-edit repair keeps 153 edits but needs independent review. Kasauti checks each candidate again. The minimum repair applies only to failures the checks found.

## How it works

Stage 1 replays the same requests under the old and proposed configurations for each live code version. It checks decisions, fees, writes and side effects against human-owned contracts. The local N1 demo ends with repair verification. The AWS deployment path continues through signing and enforcement.

```mermaid
flowchart TD
    A[Proposed change] --> V{Stage 1 replay}
    V -->|BLOCKED| R[Propose repair]
    R --> V
    V -->|REVIEW_REQUIRED| H[Await independent authorization]
    H -->|Authorized| V
    V -->|PASS| S[Sign evidence with KMS]
    S --> B{Broker checks}
    B -->|Accepted| G{Stage 2 AppConfig check}
    B -->|Rejected| X[Stop deployment]
    G -->|Rejected| X
    G -->|Accepted| D[Start rollout]
```

The broker checks the signed evidence, rollout strategy and deployment lock. Before rollout, the AppConfig `PRE_START_DEPLOYMENT` extension checks the attestation and broker intent again.

## AWS deployment evidence

In the [recorded AWS runs](docs/aws-evidence/) in `ap-south-1`, the 154-edit change was blocked. The [repaired version](docs/aws-evidence/run-20261217-135848.json) passed verification, received a KMS signature and completed deployment. The payment traffic was simulated. The December 16–17 AWS run used an earlier policy that accepted 153 edits. The current 152-edit repair has not been rerun on AWS.

| Test | Observed result |
|---|---|
| [Developer attempts a direct deployment](docs/aws-evidence/iam-gate-and-stage2-20261217.md) | IAM denied `StartDeployment`. |
| [Admin submits tampered bytes](docs/aws-evidence/iam-gate-and-stage2-20261217.md) | Stage 2 refused the version because its digest had no attestation. |
| [Request an uncovered rollout strategy](docs/aws-evidence/run-20261217-135848.json) | The broker refused `AllAtOnce`. |
| [Run cleanup with an empty plan](docs/aws-evidence/scope-guard-20261217.md) | The runtime guard allowed 0 of 149 cancellations. The verified plan cancelled its 9 remaining targets. |

See the [initial AWS probes](docs/aws-evidence/iam-and-extension-probes-20261217.md) for the isolated extension and IAM experiments.

## Benchmarks

On the [development benchmark](docs/bench.md), each gate saw 200 simulated requests. A separate 3,000-request replay classified 42 changes as harmful and 98 as harmless. Kasauti blocked all 42 harmful changes and **also blocked 8 harmless changes**.

<details>
<summary>Compare all seven approaches on seed 0</summary>

The first three result columns come from replay. The last column estimates wrong decisions during a simulated rollout. For alarm-based rollback, a block means the alarm fired after rollout began.

| Gate | Harmful changes blocked | 95% CI | Harmless changes blocked | SIMULATED wrong decisions served |
|---|---|---|---|---|
| No gate | 0/42 | 0-8% | 0/98 | 1312 |
| JSON Schema | 10/42 | 12-39% | 20/98 | 902 |
| Unit tests written from the spec | 20/42 | 32-64% | 20/98 | 902 |
| Historical invariants (mined) | 42/42 | 92-100% | 28/98 | 0 |
| Replay, crashes only | 10/42 | 12-39% | 0/98 | 1312 |
| Alarm-based rollback (20%/min, 2% error alarm) | 10/42 | 12-39% | 0/98 | 1312 |
| **Kasauti** | **42/42** | **92-100%** | **8/98** | **0** |

Across [10 seeds](docs/bench.md), Kasauti blocked 434 of 434 harmful changes and 66 of 966 harmless changes. The error-rate alarm missed incorrect decisions returned with HTTP 200.

In the [N17 sampling experiment](docs/bench.md), the raw fraction of changed requests overestimated the impact by 10.86 percentage points on average. Weighting reduced the mean bias to −0.07 percentage points. The weighted 95% interval covered the true rate in 9 of 10 seeds.

</details>

The [held-out evaluation](docs/heldout.md) used 30 cases labeled by Gemini after the rules were frozen. Of 15 harmful changes, 8 were blocked, 4 went to review and 3 passed. Three of 15 harmless changes were blocked. The [follow-up](docs/heldout-followup.md) changed the engine to refer unseen changes for review, so its results are separate.

### Stress tests

These results measure simulated traffic against an independent business-rule oracle. A review pauses deployment for a decision.

| Suite | Harmful blocked | Sent to review (harmful) | Harmful missed | Harmless blocked |
|---|---:|---:|---:|---:|
| [10,000 random changes](docs/stress10k.md) | 5,032 | 159 | **3** | 908 of 4,806 |
| [1,000 generated changes](docs/fuzz1000.md) | 506 | 25 | **1** | 75 of 468 |

Of the 4,806 harmless changes, 1,484 went to human review. The [13,000-scenario run](docs/stress10k.md) also included 1,000 malformed inputs and 2,000 deployment checks. It recorded zero crashes and zero incorrect deployment approvals **after three fixes and a rerun on the same seed**. The 1,000-change suite used a fresh seed after those fixes.

More evidence includes [90 hand-written scenarios](docs/stress.md), [106 gate tests](docs/claims.md) and [15 earlier misses](docs/fuzz1000-seed2026-before-probing.md).

## Explore more demos

Run `bun run kasauti demo <ID>` from the repository root.

| Goal | Demo ID |
|---|---|
| Inspect attestation, broker and Stage 2 refusals | `GATE` |
| Compare authorized scope with actual effects | `S6` |
| Generate a counterexample for a new admin role | `N14` |
| Compare biased sampling with a weighted estimate | `N17` |
| Reproduce a duplicate payment or retry amplification | `N18`, `N19` |
| Investigate an incident and verify a rollback | `INCIDENT` |

<details>
<summary>More scenarios and incident reproductions</summary>

- Additional scenarios include `N2 N6 N7 N9 N13 N20 N21 N22 N23 N25 S4 S5 S9 S10 S11`. The `S10` demo runs 400 gate mutations.
- [Simulated outage mechanisms](packages/engine/demo/chillar_pay/outages/) include `S1 S2 S3 S7 S8 N3 N4 N5 N10 N11`. Each module names its source postmortem.
- [Incident reproductions](docs/incidents.md) cover `I01` through `I18`, including two documented misses and one referral to review.

</details>

## Deploy on AWS

Follow the [infrastructure guide](packages/infra/README.md) for AWS credentials, permissions and the artifacts bucket. Deployment creates AWS resources and can incur charges. After deploying, run `node scripts/py.mjs -m demo.aws_flow` from `packages/engine` with the appropriate AWS profile. This runs the deployment scenario against AWS and writes records to `docs/aws-evidence/`.

<details>
<summary>AWS services and responsibilities</summary>

| Service | Job |
|---|---|
| AWS AppConfig | Hosted config versions, deployment strategies, and the `PRE_START_DEPLOYMENT` extension that is Stage 2 |
| AWS Step Functions | Stage 1 Verify: verify → repair or attest |
| AWS Lambda | Verify, repair, attest, broker (Function URL, IAM auth), Stage 2 extension |
| AWS KMS | ECDSA P-256 key that signs attestations. Only the signer role may sign |
| Amazon DynamoDB | Attestation index, deployment intents, locks, runs |
| Amazon S3 | Evidence bucket and deployment artifacts |
| AWS IAM | Restricts the broker to allowed strategies and denies direct deployment by the developer role |

</details>

## Status

A passing verdict covers the requests, contracts and tests exercised. Unseen behavior can still fail. All payment traffic and money in the demos are simulated.

Stage 1 uses Ministral 3B through Amazon Bedrock Mantle for second reviews and evidence summaries. Rule drafting remains a separate opt-in CLI command. A person must adopt a rule before it can affect enforcement. An optional second review can send a PASS to a human. The engine retains its original verdict. The reviewer cannot unblock a change, choose a repair or sign anything.

With AWS credentials and Bedrock model access, try `bun run kasauti draft-rules N1 --blind --model <bedrock-model-id>`. The recorded tests used a fake model client.

### Try a second review

See the [remaining work plan](docs/remaining-work-plan.md) for grounding fixes, automatic publication and rollout checks.

Open **Dashboard → Inspect AWS review** to see a recorded staging run. Select **Explore an escalation example** to see the separate simulated PASS escalation. Both views use static data. To review a real local run, use the following commands from `packages/engine` with the AWS extra installed and an accessible Bedrock model in `KASAUTI_REVIEW_MODEL`. The optional `--explain` flag adds a second model call. Both calls can incur charges.

```sh
export KASAUTI_REVIEW_MODEL=mistral.ministral-3-3b-instruct
python -m kasauti.cli demo N2 --json > /tmp/kasauti-run.json
python -m kasauti.cli review /tmp/kasauti-run.json --explain --json > /tmp/kasauti-review.json
```

Open the review JSON in Evidence. Files stay in the browser. Try the [sanitized live staging export](docs/aws-evidence/ministral-stage1-20261218.json). This run forced human review. Citation and number checks cannot validate every natural-language claim. The review’s reference to rate limits was unsupported. Missing model configuration produces an `unavailable` review and exit code 2. The public playground never invokes this reviewer. See [Stage 1 configuration](packages/infra/README.md#optional-second-review).

<details>
<summary>Implementation status, local tests and AWS coverage</summary>

| Area | Status |
|---|---|
| Behaviour replay, contracts, invariants, verdicts | Implemented, tested locally |
| Corrective repair (N1 keeps 152 of 154, N13 keeps 59 of 60, checked by brute force) | Implemented, tested locally |
| Attestations (in-toto/DSSE, KMS signer, offline verifier) | Implemented. Signed with KMS in AWS |
| Stage 1 Verify as a Step Functions workflow | Implemented. Runs in AWS (ap-south-1) |
| Stage 2 AppConfig extension | Implemented. Refuses unverified deployments in AWS, fails closed |
| Deployment broker (strategy binding, intents, lock, reconciliation) | Implemented. Refuses `AllAtOnce` in AWS. Reconciliation tested locally |
| Scope analysis (dedupe, bulk, wildcard/selector, cascades) and runtime scope guard (S6, N9, N16) | Implemented. The scope guard runs in AWS with KMS-signed scope grants, a transactional budget and conditional writes ([evidence](docs/aws-evidence/scope-guard-20261217.md)). The independent-approver flow for scope is local only |
| Cross-config contracts, incompatibility facts, change-set planner (N6, N7) | Implemented, tested locally |
| Weighted blast radius (N17) | Implemented, tested locally |
| Sequences (N18), fault plans (N19), mixed versions (N20), decay (N21), references (N23) | Implemented, tested locally |
| Generated counterexamples (N14), policy API with independent authorization (N22) | Implemented, tested locally |
| Rule tiers T0-T3 and lifecycle (promotion criteria, T1 override, audited weakening, provisional lapse), attestation gate pinned to the policy digest (`kasauti demo N22`) | Implemented, tested locally. Policy compiler conflict checks are pending |
| Static T0/T1 checks for risk-features and bot-features (S1 BLOCKED before replay) | Implemented, tested locally. Only risk-features has an AppConfig validator in AWS |
| Investigate and rollback (S4, S5, S9, S11, N25) | Implemented, tested locally |
| Outage reproductions, SIMULATED toy scale (S1, S2, S3, S7, S8, N3, N4, N5, N10, N11), replay under every live code version, budget comparator | Implemented, tested locally |
| Replay sandbox (VPC with DNS off and no egress, fork per request) | Implemented. Runs in AWS, 18/18 replays identical to local ([evidence](docs/validation/sandbox-families.md)) |
| Capture layer (wrapper, recorder, clock/uuid/random tape, pseudonymizer, boto3 calls taped via botocore event hooks) | Implemented and tested locally. Replayed AWS calls never reach the network. Raw urllib3 traffic is not taped, and captures are of SIMULATED traffic |
| Gate integrity: IAM deny for non-broker roles, `GATE_REMOVED` check every 5 min and real-time tamper alerts through CloudTrail, EventBridge and SNS | Implemented. MEASURED in AWS |
| Real-incident reproductions I01-I18 ([docs/incidents.md](docs/incidents.md)) | 15 caught (2 partly), I16 sent to review, 2 documented misses |
| Stress suites: 13,000 parallel, 1,000 generated, 90 hand-written, 106 gate attacks | [Stress results](#stress-tests) |
| Evidence dashboard | Static dashboard over real local runs |
| Second review of Stage 1 verdicts | Implemented and tested with a fake model client. A validated concern can escalate PASS to REVIEW_REQUIRED before signing. New stacks default to review off. Live Ministral 3B testing on simulated traffic accepted a PASS review and rejected a BLOCKED review containing an unsupported percentage. |
| Plain-English verdict summary (Ministral on Amazon Bedrock), advisory only | Implemented. Runs in the AWS Step Functions path after Review. It reads only the record, rejects any summary with a number not in the record, and fails soft. It is not used for the verdict, repair or signing. Ministral selects statements from the replay record. Code supplies the headline and next action. Live synthetic PASS and BLOCKED summaries passed validation. |
| Contract-rule drafting (Claude on Bedrock, `kasauti draft-rules N1 [--blind]`) | Implemented, tested locally with a fake model client. Each draft must hold on every replay under known-good versions and is scored on known-bad ones. Passing drafts are PROPOSED T3 rules and a contract snippet. A drafted rule cannot be enforced directly: it blocks only after a person adds it to the contract. No run against the real model yet (model access pending) |
| AWS Config rules, Lambda code signing, break-glass flow, policy compiler conflict checks | Designed, not implemented |

</details>

See the [claims and evidence index](docs/claims.md) for measurement labels and supporting records.

## Development

After [setup](#run-locally), start either app from the repository root. The ports below assume they are available.

| App | Command | Local address |
|---|---|---|
| [Next.js site, docs and dashboard](apps/kasauti/) | `bun run --cwd apps/kasauti dev --hostname 127.0.0.1` | http://127.0.0.1:3000 |
| [Vite evidence dashboard](apps/web/) | `bun run --cwd apps/web dev` | http://localhost:5173 |

```bash
bun run dev     # Start both apps
bun run data    # Regenerate dashboard evidence from engine runs
bun run check   # Run workspace lint and tests
bun run build   # Build the apps and Lambda bundle
```

See the [engine](packages/engine/README.md), [demo guide](packages/engine/demo/README.md), [infrastructure](packages/infra/README.md), [Turbo tasks](turbo.json) and [contributing guide](CONTRIBUTING.md).

## AI tools used

The team used Claude Code (Anthropic) and OpenAI Codex for planning, coding and review. See the [submission writeup](docs/submission.md).
