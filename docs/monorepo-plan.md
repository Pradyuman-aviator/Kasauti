# Monorepo plan: one command to set up, run, test and deploy

Status: DONE 17 Dec 2026. One change from the plan: `bun run dev` does not regenerate data (run IDs change every run, so the committed records would churn); `bun run data` does that on purpose.

## Goal

From a fresh clone:

```bash
bun install          # JS deps for every workspace
bun run setup        # Python venv + engine install (once)
bun run dev          # regenerate dashboard data from real engine runs, start the dashboard
bun run test         # ruff + pytest (engine) and vitest (web), in parallel, cached
bun run build        # dashboard build + Lambda bundle
bun run deploy       # CloudFormation package + deploy (needs AWS_PROFILE)
```

Turborepo runs the tasks in dependency order and caches them, so a re-run where nothing changed takes seconds.

## Target layout

```
kasauti/
├─ apps/
│  └─ web/              Vite + React dashboard (PR #65), with playground/ and verify/ under public/
├─ packages/
│  ├─ engine/           Python: kasauti/, demo/, bench/, tests/, tools/, pyproject.toml
│  └─ infra/            template.yaml, build.py, iam/
├─ docs/  spec/         unchanged
├─ package.json         bun workspaces ["apps/*", "packages/*"], scripts that call turbo
├─ turbo.json
└─ .github/workflows/ci.yml
```

Python import names do not change (`kasauti`, `demo`, `bench`), so the Lambda handlers, the CloudFormation handler strings and the tests' imports stay the same. Only file paths move.

## Tasks (turbo.json)

| Task | engine | web | infra |
|---|---|---|---|
| `setup` | `python -m venv .venv` + `pip install -e ".[dev,aws]"` | — | — |
| `lint` | `ruff check` | `tsc --noEmit` | `cfn-lint template.yaml` |
| `test` | `pytest` | `vitest run` | — |
| `data` | run N1, N2, S6 and write JSON to `apps/web/public/data/` | — | — |
| `dev` | — | `vite` (dependsOn `engine#data`) | — |
| `build` | — | `tsc -b && vite build` | `build.py` (dependsOn `web#build`) |
| `deploy` | — | — | package + deploy (`cache: false`, dependsOn `build`) |

The engine's `package.json` scripts call Python through a small `scripts/py.mjs`. It picks `.venv/Scripts/python.exe` on Windows and `.venv/bin/python` elsewhere, so one script works on both and no extra tool is needed.

## What has to change besides moving files

1. `packages/infra/build.py`: the `ROOT` paths to `kasauti`/`demo`/contracts, and it must copy the **built** dashboard (`apps/web/dist`), not the source. After PR #65 the source is no longer servable as static files.
2. Tests that build paths from `parents[2]` (for example `test_rule_lifecycle.py`), and any `demo/chillar_pay/contracts` paths.
3. CI: `oven-sh/setup-bun` + `setup-python`, then `bun install && bun run setup && bun run lint test`.
4. `Makefile`: removed, replaced by the root scripts.
5. Dashboard data: `web/data/*.json` is committed by hand today. The `engine#data` task produces it from real runs, so the dashboard always shows current engine output.
6. README "Try it" and `infra/README.md`: the commands above. Links in `docs/` that point at `kasauti/...` or `demo/...` get rewritten (a few, scripted).

## Order (one commit per step, pushed as we go)

1. **Merge PR #65 first** (Aniket's dashboard). Moving `web/` before it lands would conflict with all of it. A short freeze on other PRs starts here.
2. `git mv` into the new folders. This is a pure move with no edits, so `git log --follow` keeps history.
3. Fix paths (build.py, tests, contracts) until `pytest` is green again.
4. Root `package.json`, `turbo.json`, workspace `package.json`s and `py.mjs`.
5. The `engine#data` exporter; the dashboard reads from `public/data/`.
6. CI on turbo.
7. Redeploy the AWS stack from the new layout and rerun `demo.aws_flow` as a smoke test.
8. README, infra README, CONTRIBUTING. The freeze ends.

Estimate: 2-3 hours, with the freeze during steps 2-6 (about 1.5 h).

## Decisions

- **Package manager: bun.** PR #65 already ships `bun.lock`. Pradyuman's machine needs bun installed (it currently has npm and pnpm only).
- **Not moved:** `docs/` (including `docs/aws-evidence/`, which is linked from the README and the submission) and `spec/`.
- **Risk:** this is a late structural change before a Sunday 20:00 IST deadline. Step 7 is what proves nothing in AWS broke. If it fails, revert to the pre-move commit; the move is isolated in its own commits.
