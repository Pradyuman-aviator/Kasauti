# Replay sandbox validation (issues #6, #7)

Each isolation family has a test that builds a **deliberately broken** sandbox and checks that the check notices. A check that passes on a broken setup would be worthless.

| Family | Broken setup the test builds | Test | AWS evidence |
|---|---|---|---|
| Network | DNS backstop bypassed | `test_network_isolation_detects_bypassed_dns_backstop` | VPC with DNS off and no egress: DNS fails after a 20 s stall; 1.1.1.1:443 and TEST-NET time out (`aws-evidence/iam-and-extension-probes-20261217.md`, Q7). Note: those VPCs also had no internet gateway or NAT, so the connect block can't be credited to the security group alone |
| Dependency interception | Tape bypassed, so an unrecorded call reaches the network | `test_dependency_interception_detects_bypassed_tape` | A service that tries DNS and HTTPS inside the AWS sandbox is stopped with `TAPE_MISS` before reaching the network (`aws-evidence/sandbox-20261217-140354.json`) |
| Credentials | Child process inherits unscrubbed AWS credentials | `test_iam_credential_environment_detects_unscrubbed_child` | Sandbox role denies `ec2:*` and has no data-plane permissions (template) |
| IAM policy | Broken allow policy, incomplete simulator evidence | `test_iam_policy_simulator_detects_broken_allow_policy`, `..._rejects_incomplete_evidence` | Strategy-scoped and deny policies MEASURED in AWS (`aws-evidence/iam-gate-and-stage2-20261217.md`) |
| Process | State reused between forked requests | `test_process_isolation_detects_reused_process_state` | One fork per request in the sandbox Lambda |

## Replay fidelity in AWS (MEASURED, SIMULATED traffic)

`python -m demo.aws_sandbox` sends N1 requests under v42 and v43 to the runner Lambda, which invokes the sandbox Lambda in the isolated VPC.

- **18 of 18 replays were identical to local replay**, including the 5 payments that flip from DECLINE to APPROVE under v43.
- Evidence: `aws-evidence/sandbox-20261217-140354.json`.

The fork-based tests are Linux-only and are skipped on Windows. They run in CI (Ubuntu) and in the Lambda.
