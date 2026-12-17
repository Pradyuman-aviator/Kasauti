# Runtime scope guard in AWS (17 Dec 2026, ap-south-1)

MEASURED in AWS on a SIMULATED inventory: 40 merchants and 400 UPI AutoPay mandates, 120 of them in `SELECTED`.
Every count below was read back from DynamoDB. Raw record: [scope-guard-20261217-090012.json](scope-guard-20261217-090012.json).
Reproduce with `AWS_PROFILE=<profile> python -m demo.aws_scope_guard`.

## What is deployed

| Piece | Role | Can change the inventory? |
|---|---|---|
| `ScopeAttestFunction` | signer role (the only role KMS lets sign) | No. It scans the inventory, measures the job's effect, and signs a scope grant only on PASS |
| `CleanupFunction` (`nightly_cleanup`) | job role | No. IAM explicitly denies Put/Update/Delete/BatchWrite/PartiQL writes on `MandatesTable` |
| `ScopeGuardFunction` | guard role | Yes, and it is the only one. `UpdateItem`/`DeleteItem` on `MandatesTable`; budget writes limited to `SCOPEBUDGET#*` keys |

Before each destructive call, the guard:

1. loads the run's scope grant and verifies its KMS signature against the pinned public key;
2. refuses if the grant is revoked, expired, or not a scope PASS for this job and run;
3. refuses if the plan version the job runs is not the attested one;
4. refuses any target outside the signed target set (its digest is checked too);
5. takes one slot of the authorization budget in a DynamoDB transaction, so retries and parallel workers count once and the total never passes the limit;
6. acts with a conditional write (`type = mandate AND status = SELECTED`), skipping targets that changed since verification.

Anything that can't be checked refuses (fail closed).

## Run

Authorization: up to 12 targets, by `role/ops-lead`, for changes authored by `role/cleanup-agent`.

| # | Scenario | Result |
|---|---|---|
| 1 | Scope verify the Cloudflare-shaped plan (empty `pending_delete` means every `SELECTED` mandate) | **BLOCKED**, "Authorized <= 12. Effect 120 of 440." No grant signed |
| 2 | Scope verify plan A (10 listed mandates) | **PASS**, "Effect 10 of 440". Grant signed by KMS |
| 3 | Drift: one plan-A target re-enabled by the customer; 30 more mandates enter `SELECTED` | 149 now `SELECTED` |
| 4 | The buggy empty plan reaches the job anyway, holding plan A's grant | 149 attempted, **0 executed**: all refused "config version is not the attested one". The job role's own direct write: **AccessDeniedException** |
| 5 | Guard asked to cancel the re-enabled target | **skipped**: "target changed since verification (condition failed)" |
| 6 | Plan A runs as verified | 9 of 9 attempted executed (the 10th was re-enabled, so not selected) |
| 7 | Rogue call: a newly selected mandate, with plan A's grant and version | **refused**: "target not in the attested target set" |
| 8 | Plan D (5 more listed mandates) verified PASS under the same authorization | **2 executed, 3 refused** "authorization budget exhausted" (10 slots used by plan A, including the skipped target) |
| 9 | Plan D's grant revoked, its last target retried | **refused**: "scope grant revoked" |
| 10 | Final inventory | 11 `CANCELLED`, all by attested runs; 138 `SELECTED`; 251 `ACTIVE` |

Timings (MEASURED, warm, one run): a guard decision took 110-144 ms round trip from the client, including signature verification. The job asking the guard 149 times took 11.2 s.

## Limits

- The plan arrives in the cleanup event. In production the job would read `cleanup-plan` from AppConfig. The guard binds to the plan version that the job reports. If a job lied about its version, checks 4-6 would still limit it to the signed target set, the budget and the conditional write.
- The authorization record is passed to `ScopeAttestFunction` by the caller. The measure step refuses self-authorization (author == approver gives REVIEW_REQUIRED, so nothing is signed). The independent-approver flow with MFA is not deployed in AWS.
- A slot stays used when its conditional write is skipped (step 5). This is deliberate, because it keeps the count safe when workers run in parallel. It does mean a skipped target consumes budget.
- The inventory, merchants and mandates are SIMULATED. The AWS calls, IAM decisions, signatures and DynamoDB writes are real.
