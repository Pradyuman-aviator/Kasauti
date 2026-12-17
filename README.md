# Kasauti (कसौटी)

**Kasauti tests what a configuration change will *do* before it reaches production, proposes the smallest correction when it fails, signs the evidence, and refuses AWS AppConfig deployments that lack it.**

Built for WeMakeDevs Winter Hacks (17–20 Dec 2026) on AWS. Work in progress.

## Status

Every component is labelled honestly. Nothing is **Implemented** without a test or console evidence.

| Component | Status |
|---|---|
| Demo service: Chillar Pay `score_payment` (SIMULATED) | In progress |
| Diff into change units | In progress |
| Behaviour comparison, contracts, invariants | In progress |
| Local replay and verdicts | In progress |
| Corrective repair | In progress |
| Capture layer, replay sandbox | Designed, not implemented |
| Stage 1 Verify (Step Functions) | Designed, not implemented |
| Attestations (KMS, in-toto/DSSE) | Designed, not implemented |
| Stage 2 enforcement (AppConfig extension) | Designed, not implemented |
| Deployment broker | Designed, not implemented |
| Everything else in the design | Designed, not implemented |

## Quick start

```bash
python -m venv .venv && .venv\Scripts\activate      # or: source .venv/bin/activate
pip install -e ".[dev]"
pytest
python -m kasauti.cli demo N1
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
