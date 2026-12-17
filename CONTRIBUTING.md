# Working on Kasauti

Two people, one structure. The design is `Kasauti - design doc.md` (v0.4); every issue links the section it implements.

## Setup (once)

```bash
git clone https://github.com/Pradyuman-aviator/Kasauti.git
cd Kasauti
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest              # must be green before you start
```

No `.env` is needed for the local engine. AWS access: each person gets their own IAM user in the team account. Never share keys, never commit them.

## Who owns what

| Area | Owner |
|---|---|
| `kasauti/capture`, `sandbox`, `compare`, `diff`, `corpus`, `generate`, `rules`, `policyapi`, `blast`, `graph`, `repair`, `sequences`, `faults`, `rollout`, `decay`, `refs`, `web/` | Aniket (roles A + B) |
| `kasauti/verify`, `attest`, `enforce`, `broker`, `scope`, `scopeguard`, `investigate`, `playground`, `infra/`, `spec/`, `docs/`, CLI | Pradyuman (roles C + D) |
| `demo/`, `bench/` | Both (held-out set in `bench/heldout/` is written by Pradyuman, who writes no rules) |

Each package's `__init__.py` or folder `README.md` names its design doc section and issue numbers.

## Interfaces (agree before changing)

The JSON shapes in design doc §10 are the contract between the two halves: behaviour record (§10.3), contract YAML (§10.4), attestation statement (§10.5), verdict record (§10.6), action record (§10.9). Change them only by a PR that both review.

## Workflow

- One branch per issue: `feat/12-corrective-repair`, `fix/14-stage2-timeout`.
- Small commits, Conventional Commit prefixes: `feat:`, `fix:`, `test:`, `docs:`, `chore:`. Push right away.
- PR into `main` with `Closes #<issue>` in the description. CI (ruff + pytest) must pass.
- Nothing is marked **Implemented** in the README status table without a test or console evidence. Every number carries MEASURED, ESTIMATED or SIMULATED.

## Checkpoints

The milestones on GitHub hold each day's checkpoint. Thu: N1's semantic diff locally + Stage 2 refusing unsigned deploys. Fri: the full N1 demo spine in AWS. Sat: P1 + bench numbers. Sun: submit by 20:00 IST.
