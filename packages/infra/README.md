# packages/infra

The optional replay Lambda pair is enabled with `EnableReplaySandbox=true`.
The `ReplayRunnerName` stack output identifies the runner. Invoke it with a JSON
object containing `source: "SIMULATED"` and a `jobs` array. Each job contains an
allowlisted `handler` (`score_payment` or `price_quote`), a `request`, a versioned
configuration `snapshot`, and optionally its `tape` entries. The response keeps
input order and reports a status per job.

After enabling the replay stack, collect the four isolation checks with
(from `packages/engine`) `python -m kasauti.aws.sandbox_evidence --runner RUNNER_NAME --sandbox STACK-replay-sandbox`.
Use an AWS profile authorized to invoke the runner, describe its VPC and Lambda
configuration, and simulate the sandbox role. The command reports network,
credential handling, process state, and dependency replay separately. IAM policy
decisions are labeled as simulations.

SAM template for the AWS side of Kasauti (design doc §6). Owner: Pradyuman.

## What it creates

| Resource | Job |
|---|---|
| AppConfig app `chillar-pay`, envs `prod` and `staging`, profiles `risk-features` and `pricing`, strategy `lin20-5m` | The configs Kasauti guards |
| `EnforceFunction` + AppConfig extension on `PRE_START_DEPLOYMENT`, associated at the application level | Stage 2: refuses deployments without a valid attestation and broker intent |
| `VerifyStateMachine` (Step Functions Standard) with Verify, Repair and Attest Lambdas | Stage 1 |
| `BrokerFunction` with a Function URL (AWS_IAM) | The only path to `StartDeployment` |
| KMS key `ECC_NIST_P256` (SIGN_VERIFY) | Signs attestations; only the signer role may sign |
| DynamoDB table, S3 evidence bucket | Attestation index, intents, locks, runs |
| `DenyDirectDeployPolicy` | Attach to every human, CI and agent role so only the broker deploys |
| Budget alert (optional email) | Protects the free credits |

## Prerequisites (one time)

1. An IAM user or SSO role with admin rights in the team account. **Not root.**
2. `aws configure`: region **`ap-south-1`**.
3. `aws sts get-caller-identity` must work.
4. An S3 bucket for deployment artifacts: `aws s3 mb s3://kasauti-artifacts-<your-suffix>`.

## Build and deploy (no SAM CLI or Docker needed)

From the repository root, after `bun install` and `bun run setup`:

```bash
KASAUTI_ARTIFACTS_BUCKET=kasauti-artifacts-<your-suffix> \
KASAUTI_PARAMS="BudgetEmail=<you@example.com>" \
bun run deploy
aws cloudformation describe-stacks --stack-name kasauti --query "Stacks[0].Outputs"
```

`bun run deploy` lints the template, builds the dashboard and the Lambda bundle
(`build.py` copies the engine and `apps/web/dist` into `build/`), then runs
`aws cloudformation package` and `deploy`. Optional variables: `AWS_REGION`
(default `ap-south-1`), `KASAUTI_STACK` (default `kasauti`), `KASAUTI_PARAMS`
(space-separated `Key=Value` overrides) and `AWS_CLI` (path to the AWS CLI).
`bun run build` alone produces the bundle without deploying.

## Gate tamper alerts

Two layers watch the gate itself:

- **Push (seconds to minutes):** a single-region CloudTrail trail (`kasauti-gate-trail`, write-only management
  events) feeds an EventBridge rule. `TamperAlertFunction` alerts to the SNS `AlertTopic` on writes to the gate's
  controls: removing or changing an AppConfig extension or its association, redefining or deleting a deployment
  strategy, deleting the guarded app, environment or profile, changing the Stage 2 Enforce function (code,
  configuration, concurrency, permissions) and disabling, scheduling deletion of, or re-policying the signer key.
  Failed attempts alert too, labelled `GATE_TAMPER_ATTEMPT`.
- **Poll (every 5 minutes):** the reconciler checks the association is still in place (`GATE_REMOVED`), so the
  alarm still fires if someone removes the push path first.

Prove it with `AWS_PROFILE=<profile> python -m demo.aws_tamper` from `packages/engine`: it attaches an AWS-owned
extension to a throwaway app, deletes the association, and waits for the alert (it never touches the real gate).

Not covered: IAM is a global service, so its CloudTrail events reach EventBridge only in us-east-1; detaching
`DenyDirectDeployPolicy` is not alerted by this stack. Subscribe an email or chat endpoint to `AlertTopic` to
receive alerts; the stack creates none.

## Known deviations from the design doc (stated honestly)

- Stage 2 fetches the signer public key with `kms:GetPublicKey` at cold start instead of bundling it in a code-signed package (P2: code signing).
- Evidence bucket uses SSE-S3, not SSE-KMS, to keep KMS costs down.
- The conflicting-update guard (`LatestDeploymentNumber`) is not passed yet; the broker's environment lock plus reconciliation by action token prevents duplicate deployments. Confirm the parameter in the #1 sandbox tests.
- The corpus replayed in AWS is SIMULATED demo traffic until the capture layer (#5) is deployed.

## Public site and judge playground

Deploy with a random session secret to enable the public site: one Lambda Function URL serves the built dashboard (`apps/web/dist`) and the playground API at `/api/playground/*` on a single HTTPS origin. (CloudFront isn't used because new AWS accounts must be verified by AWS Support before they can create distributions.)

```bash
SECRET=$(python -c "import secrets;print(secrets.token_urlsafe(40))")
KASAUTI_ARTIFACTS_BUCKET=kasauti-artifacts-<your-suffix> KASAUTI_PARAMS="PlaygroundSecret=$SECRET" bun run deploy
```

The playground signs with its own KMS key, which the real Stage 2 never trusts. It has per-session rate limits, a daily cap and a kill switch (`KASAUTI_PLAYGROUND_DISABLED=1`).
