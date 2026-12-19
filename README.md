# Kasauti (कसौटी)

![Kasauti — Verify config changes before deployment](apps/kasauti/public/kasauti-og.png)

[![CI](https://github.com/Pradyuman-aviator/Kasauti/actions/workflows/ci.yml/badge.svg)](https://github.com/Pradyuman-aviator/Kasauti/actions/workflows/ci.yml)
![Python 3.10 or newer](https://img.shields.io/badge/Python-3.10%2B-306998)
![Bun](https://img.shields.io/badge/Bun-1.4.5-262626)
![Next.js](https://img.shields.io/badge/Next.js-16-171717)
![AWS AppConfig](https://img.shields.io/badge/AWS-AppConfig-ffb52e)

**Would yesterday’s payments get the same decision under tomorrow’s rules?**

Kasauti replays requests under both configurations, finds the edits behind a risky decision and tests a repair. At rollout, it checks that AWS AppConfig is deploying the version the team approved.

[**Try the payment demo**](https://3rckvefrfdnfbuon65dh45c3ea0ubldj.lambda-url.ap-south-1.on.aws/playground/?preset=N1) · [Run locally](#run-locally) · [Architecture](#architecture) · [AWS evidence](#aws-deployment-evidence) · [Benchmarks](#benchmarks)

[![Watch the Kasauti pitch, version 3, 2 minutes 56 seconds](docs/pitch.svg)](docs/video/Kasauti-v3.mp4)

## The payment that slipped through

A merchant is about to start a holiday sale. The payments team refreshes 154 risk settings. The JSON passes validation. Every request returns HTTP 200. Yet a payment from a new device changes from **DECLINE** to **APPROVE**.

Two edits interact. One removes the velocity limit. The other lets a new device inherit the merchant’s default approval. The team’s [contract](packages/engine/demo/chillar_pay/contracts/) forbids new approvals for previously declined risky payments.

| Simulated replay | Payments | New risky approvals | Edits kept after repair |
|---|---:|---:|---:|
| [Public playground](https://3rckvefrfdnfbuon65dh45c3ea0ubldj.lambda-url.ap-south-1.on.aws/playground/?preset=N1) | 600 | **9** | 152 of 154 |
| [Local N1 run](apps/kasauti/public/data/n1.json) | 2,000 | **37** | 152 of 154 |

The public service [caps each replay](packages/engine/kasauti/playground/service.py) at 600 requests. Both runs use simulated Chillar Pay traffic. These counts measure changed decisions, without estimating fraud losses.

## Try the product

### 1. Find the decision

Open the [N1 playground](https://3rckvefrfdnfbuon65dh45c3ea0ubldj.lambda-url.ap-south-1.on.aws/playground/?preset=N1) and select **Verify**. Expand **Examples** under `no-new-risky-approvals` to inspect a payment that changed. The verdict is `BLOCKED`.

The 52 payments that changed from `STEP_UP` to `APPROVE` are a separate group. That intended change needs independent authorization.

### 2. Test a repair

Under **Repair options**, select **Apply this repair** for the option that keeps **152 of 154** edits. Select **Verify** again. The repaired configuration should pass.

Each alternative keeps one more edit and requires independent review. Kasauti replays each candidate to check the result.

### 3. Test the deployment check

In **Deployment test**, keep the linear strategy and select **Sign & deploy**. The simulator accepts the repair.

Now check **Tamper after signing** and repeat. Expect **Deployment refused** because the configuration changed after approval.

The playground uses a separate signing key and simulates AppConfig. See [AWS deployment evidence](#aws-deployment-evidence) for recorded tests against AWS.

<p align="center"><img width="310" src="docs/n1-playground.png" alt="Playground verification showing nine risky approvals and three repairs"></p>

## Run locally

From the repository root, use Bun (the project pins 1.4.5), Node.js and Python 3.10+ with virtual environment support. No AWS credentials are needed.

```bash
bun install --frozen-lockfile
bun run setup
bun run kasauti demo N1
```

Expect **BLOCKED** for version 43. Inspect [payment p_42_00013](apps/kasauti/public/data/n1.json) for an example of the change from version 42.

| Configuration | Replay verdict | What happened |
|---|---|---|
| All 154 edits | `BLOCKED` | 37 requests violated `no-new-risky-approvals`. |
| Revert both edits | `PASS` | The other 152 edits passed verification. |
| Revert only `fallback` | `REVIEW_REQUIRED` | The remaining velocity edit falls outside IA-12. |
| Revert only `velocity_limit_per_hour` | `REVIEW_REQUIRED` | 185 decisions changed from step-up to approve. This intended change needs independent authorization. |

## Why replay decisions?

| Check | What it can tell the team |
|---|---|
| JSON Schema | Whether a setting has an allowed type or value. Both edits in N1 are valid. |
| Custom validator | Whether a combination violates a rule the team has already encoded. |
| Kasauti replay | Which payments change and whether those decisions violate the contract, even when every response succeeds. |
| Rollout monitoring | Whether live traffic reveals a problem the replay missed. Keep business alarms and canaries enabled. |

Start with a service where you can isolate writes, replay representative inputs and agree on outcomes to protect. A simple range check may be enough for a display setting. See [adoption requirements and trade-offs](docs/engineering.md#design-trade-offs).

## Architecture

```mermaid
flowchart TD
    A[Baseline and candidate] --> V[Stage 1 - Verify behavior]
    B[Recorded inputs and contract] --> V
    V --> D{Final verdict}
    D -->|Blocked| R[Propose repair if eligible]
    R -->|Recheck| V
    D -->|Review required or inconclusive| H[Stop for review or evidence]
    D -->|Pass| S[Sign deployment evidence]
    S --> K[Broker checks rollout and records intent]
    K --> E{Stage 2 - Match version and intent?}
    E -->|Yes| L[Start AppConfig rollout]
    E -->|No| X[Refuse deployment]
```

**Stage 1** checks the proposed behavior. The [verifier](packages/engine/kasauti/verify/engine.py) repeats the baseline to detect noise and confirms changed results. The [repair search](packages/engine/kasauti/repair/) tests subsets of edits.

**Stage 2** checks the actual release. The [AppConfig extension](packages/engine/kasauti/enforce/extension.py) checks the configuration digest and [broker request](packages/engine/kasauti/broker/broker.py) before rollout. Expired or mismatched evidence stops deployment.

### AWS services

| Service | Responsibility |
|---|---|
| Step Functions and Lambda | Run verification, repair, optional review and signing. Lambda also hosts the playground and deployment checks. |
| KMS and IAM | Sign attestations and restrict who can sign or deploy. |
| S3 and DynamoDB | Store evidence and track attestations, deployment intents and locks. |
| AppConfig | Host configuration versions and invoke Stage 2 before rollout. |
| Amazon Bedrock | Provide optional second reviews and evidence summaries using Ministral 3B. |

### Try a second review

Open **Dashboard → Inspect AWS review** to inspect a recorded staging run. A validated concern can escalate a pass to human review. The model cannot unblock a change, choose a repair or sign evidence.

The [staging export](docs/aws-evidence/ministral-stage1-20261218.json) includes an unsupported claim about rate limits. Check the underlying record before relying on a summary. The public playground never calls the reviewer.

See the [Bedrock walkthrough](docs/engineering.md#try-a-second-review) for local commands and model access requirements.

## AWS deployment evidence

In the [December 17 AWS run](docs/aws-evidence/run-20261217-125626.json) in `ap-south-1`, Step Functions returned `BLOCKED` for version 17. Under the policy then in effect, a repair keeping **153 of 154** edits passed. Version 18 received an attestation and deployment 2 reached `COMPLETE`. The traffic was simulated. The current **152-edit** repair passes local and playground verification. It has not been rerun through this AWS deployment workflow.

| Test | Observed result |
|---|---|
| [Developer attempts a direct deployment](docs/aws-evidence/iam-gate-and-stage2-20261217.md) | IAM denied `StartDeployment`. |
| [Admin submits tampered bytes](docs/aws-evidence/iam-gate-and-stage2-20261217.md) | Stage 2 refused the version because its digest had no attestation. |
| [Request an uncovered rollout strategy](docs/aws-evidence/run-20261217-122836.json) | The broker rejected `AllAtOnce` for version 11 because the attestation covered a different strategy. |
| [Run cleanup with an empty plan](docs/aws-evidence/scope-guard-20261217.md) | The runtime guard allowed 0 of 149 cancellations. The verified plan cancelled its 9 remaining targets. |

See the [initial AWS probes](docs/aws-evidence/iam-and-extension-probes-20261217.md) for the isolated extension and IAM experiments.

## Benchmarks

On the [development benchmark](docs/bench.md), each method saw 200 simulated requests. A separate replay of 3,000 requests classified the changes. Blocking a harmless change counts as a false alarm.

| Method | Harmful blocked | Harmless blocked |
|---|---:|---:|
| JSON Schema | 10/42 | 20/98 |
| Spec-based unit tests | 20/42 | 20/98 |
| Historical invariants | 42/42 | 28/98 |
| **Kasauti** | **42/42** | **8/98** |

Kasauti matched historical invariants on harmful changes and blocked 20 fewer harmless changes in this run.

**Held-out results were weaker.** After the rules were frozen, [30 new cases](docs/heldout.md) exposed three harmful changes that passed. Of the other 12 harmful changes, eight were blocked and four went to review. Three of 15 harmless changes were blocked.

The [follow-up evaluation](docs/heldout-followup.md) tested a revised engine. The [stress results](docs/engineering.md#stress-tests) include missed cases and the cost of manual review.

## Limitations

- A pass covers the inputs and rules exercised. Rare sequences and unseen dependency behavior can escape replay.
- A repair minimizes reversions for the failures found. The team still needs to confirm business intent.
- The demos use simulated traffic. Production throughput, operating costs and time saved remain unmeasured.

## Development

After setup, run the dashboard tests from the repository root with `bun test ./apps/kasauti/scripts/`.

See the [contributing guide](CONTRIBUTING.md) for workspace checks and the [site guide](apps/kasauti/README.md) for local preview instructions.

## Documentation

| I want to… | Start here |
|---|---|
| Understand replay and deployment | [Engineering guide](docs/engineering.md#architecture) · [Engine](packages/engine/README.md) |
| Try another failure scenario | [Demo catalog](docs/engineering.md#explore-more-demos) · [Incident reproductions](docs/incidents.md) |
| Deploy a stack | [AWS setup and costs](docs/engineering.md#deploy-on-aws) · [Infrastructure](packages/infra/README.md) |
| Check a result | [Claims and evidence](docs/claims.md) · [Implementation status](docs/engineering.md#status) |

## Acknowledgements

A *kasauti* is a touchstone used to test gold. Built for [WeMakeDevs Winter Hacks](https://www.wemakedevs.org/aws/winter), 17–20 December 2026.

The team used Claude Code, OpenAI Codex and Google Gemini for development and review.
