# Kasauti evidence dashboard

From the repository root, install and start the frontend with Bun.

```sh
cd web
bun install --frozen-lockfile
bun run dev
```

Open the URL printed by Vite. To use the playground API locally, run
`python -m kasauti.playground.dev` from the repository root in a second
terminal. Vite proxies `/api/playground` to this server on port 8787.

- `src/features/evidence/` contains fixture loading, gate metadata, and evidence panels.
- `src/components/ui/` contains shared shadcn primitives.
- `public/data/` contains the recorded N1, N2, and S6 fixtures.
- `public/playground/` and `public/verify/` contain the standalone pages.
- `dist/` contains the production site after `bun run build`.

Use `bun run test` for the frontend checks. After building, open
`http://127.0.0.1:8787/` through the Python dev server to exercise the
production assets and the local API on the same origin.

## AWS

From the repository root, run `python infra/build.py` to install the locked
frontend dependencies, build the web app, and copy `web/dist/` into
`build/lambda/web/`. The existing Lambda Function URL serves the dashboard at
`/`, the playground at `/playground/`, the verifier at `/verify/`, and the
playground API at `/api/playground/*`. Follow the [AWS deployment guide](../infra/README.md)
to package and deploy the stack.
