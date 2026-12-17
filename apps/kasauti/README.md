# Kasauti public site

This Next.js app contains the landing page, dashboard and developer guide.
The Fluid Functionalism Base UI registry lives in `components/ui`; landing
sections share components in `components/landing`. Dashboard pages share the
shell and evidence modules in `dashboard`.

Run `npm run dev` here after installing workspace dependencies from the
repository root. Build the static export with `bun run build` from this app.
For a same-origin preview with the playground API, bundle the export from the
repository root:

```sh
KASAUTI_SITE_DIST=apps/kasauti/out node packages/engine/scripts/py.mjs ../infra/build.py
PYTHONPATH="$PWD/packages/infra/build/lambda" packages/engine/.venv/bin/python -m kasauti.playground.dev --port 8787
```

The root `bun run build` packages this export by default. The previous Vite
app remains available in `apps/web` for comparison. The Klarhimmel registry
template informed the guide structure; the app uses the Fluid component system.
