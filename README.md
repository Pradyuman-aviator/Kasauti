# Kasauti (कसौटी)

**Kasauti tests what a configuration change will *do* before it reaches production, proposes the smallest correction when it fails, signs the evidence, and refuses AWS AppConfig deployments that lack it.**

Built for WeMakeDevs Winter Hacks (17–20 Dec 2026) on AWS. Work in progress.

## Status

Every component is labelled honestly. Nothing is **Implemented** without a test or console evidence.

| Component | Status |
|---|---|
| Demo service: Chillar Pay `score_payment` (SIMULATED) | Implemented (local; tests) |
| Diff into change units | Implemented (tests) |
| Behaviour comparison, contracts, invariants | Implemented, local engine (tests) |
| Local replay and verdicts | Implemented, in-process replay; AWS sandbox not yet (tests) |
| Corrective repair (ddmin conflicts + minimum-weight hitting set + full re-verify) | Implemented, local (tests): N1 keeps 153 of 154 |
| Scenario N2: pricing unit slip | Implemented, local (tests) |
| Scope analysis: intent vs effect, cascades, attested target set (S6, N8) | Implemented, local (tests) |
| Runtime scope guard logic (N16) | Implemented, local logic (tests); AWS wiring not yet |
| Discovery set vs weighted estimation sample; blast-radius rate with bootstrap interval (N17) | Implemented, local (tests). Measured: naive fraction 6.5x the true rate; weighted 95% interval covered the true rate in 9 of 10 seeds |
| Stateful sequence replay with a DynamoDB-subset store; state invariants (N18) | Implemented, local (tests). Single-request replay: 0 differences; sequence replay: BLOCKED |
| Deterministic fault plans; attempts counted across retry layers (N19) | Implemented, local (tests). Attempts per request 3 -> 9 under timeouts: BLOCKED |
| Policy-change API: independent MFA authorizer, no silent weakening, authors can't weaken own contracts (N22) | Implemented, local (tests); not yet behind an AWS API |
| Capture layer, replay sandbox | Designed, not implemented |
| Stage 1 Verify (Step Functions) | Designed, not implemented |
| Attestations: in-toto statement, DSSE, ECDSA P-256 signing (KMS signer + local), offline verifier, Stage 2 checks 1-9 | Implemented, local (tests; openssl verifies offline); KMS signing not yet run in AWS |
| Stage 2 enforcement logic: checks 1-11, refusal messages (N12 tamper suite) | Implemented, local (tests); not yet deployed as an AppConfig extension |
| Deployment broker: strategy binding, intents, lock, action states, reconciliation (N15, N26) | Implemented, local with a stand-in AppConfig (tests); not yet in AWS |
| Everything else in the design | Designed, not implemented |

## Quick start

```bash
python -m venv .venv && .venv\Scripts\activate      # or: source .venv/bin/activate
pip install -e ".[dev]"
pytest
python -m kasauti.cli demo N1     # verify + corrective repair
python -m kasauti.cli demo N2     # pricing unit slip
python -m kasauti.cli demo S6     # scope: empty selector
python -m kasauti.cli demo GATE   # attestation, broker, Stage 2 refusals
python -m kasauti.cli demo N17    # biased sampling vs weighted estimate
python -m kasauti.cli demo N18    # duplicate payment needs a sequence
python -m kasauti.cli demo N19    # retry amplification under a fault plan
```

## Layout

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, ownership and workflow. Each package's docstring names the design doc section and issue it implements.

```
kasauti/      the engine (capture, sandbox, compare, diff, repair, verify, attest, enforce, broker, ...)
demo/         Chillar Pay demo service, generator, traffic, contracts, scenarios
bench/        benchmark harness, baselines, held-out set
web/          evidence dashboard
infra/        SAM template, IAM policies
spec/         attestation predicate spec
docs/         status, claims, AWS evidence
tests/        unit and integration tests
```

## AI tools used

Claude Code (Anthropic) was used for planning and coding. The full list goes in the submission writeup.
