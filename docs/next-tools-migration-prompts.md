# Move Playground and Verify into the Next.js App Router

Use this implementation sequence with the [existing UI and behavior plan](next-tools-ui-plan.md). The goal is two native React pages in the existing dashboard shell. Retire the two hand-written HTML entries from the Next.js public directory. Keep the static export that Lambda serves. Generated HTML in `out/` is expected.

## What visitors should see

| Existing bookmark to preserve | Canonical link | New page under `apps/kasauti/` |
| --- | --- | --- |
| [Playground with N1](http://localhost:3000/playground/index.html?preset=N1) | `/playground/?preset=N1` | `app/(dashboard)/playground/page.tsx` |
| [Verify](http://localhost:3000/verify/index.html) | `/verify/` | `app/(dashboard)/verify/page.tsx` |

A visitor opening either bookmark gets the dashboard sidebar, mobile navigation, theme and keyboard skip link once. Playground opens with N1 selected and waits for an action. Verify opens with empty fields and can check a pasted envelope locally. Neither route embeds an iframe or mounts the old DOM scripts.

## Decisions before coding

- **Routing.** Keep [static export and trailing slashes](../apps/kasauti/next.config.ts). Use the [dashboard layout](../apps/kasauti/app/%28dashboard%29/layout.tsx) and server page metadata. Put interactive islands in client components. Wrap query readers in Suspense. Move each old public index in the same change that adds its page to prevent competing output files.
- **Local development.** Run the Python playground service on 127.0.0.1:8787. In the development phase only, use Next rewrites for the two explicit index paths and for `/api/playground/:path*`. Keep the query intact. If necessary, enable export only for production builds to avoid incompatible dev configuration. Confirm the browser sends its session cookie on the second request. Keep all rewrites out of the production export.
- **Production.** [Lambda](../packages/engine/kasauti/playground/site.py) serves the exported directory indexes and handles the API on the same origin. Verify both URL forms load the same app including chunks, route data, config and samples. No production Next server is required.
- **Compatibility.** The [Python static root](../packages/engine/kasauti/paths.py) and existing web tests use the separate Vite workspace. Leave that app intact. Preserve offline verification as a downloadable archive outside the two routes. Share verification helpers between the archive and React. Keep sample bytes unchanged.
- **Scope.** Change these two routes, their shared navigation, supporting tests and docs. Leave the engine verdict rules, signed formats, AWS resources and unrelated pages alone.

## Implementation prompts

Run these prompts in order. Give each step the previous step’s changed paths, test results and open issues. Require a short evidence summary after each step. Resolve failed checks before removing the corresponding fallback.

### 1. Record the current behavior

> Read apps/kasauti/AGENTS.md and the installed Next.js guides for App Router, static export, routing and search parameters. Trace public/playground/playground.js and public/verify/verify.js from inputs to outcomes. Record API bodies, cookies, error responses, preset IDs, keyboard actions, sample paths and offline dependencies. Capture the two exact bookmarks at desktop and mobile sizes. Build a parity test matrix using simulated data. Use mocks for deployment. Return the matrix and source paths before editing the UI.

**Exit check.** The matrix distinguishes existing behavior from planned changes. It covers all five presets, both sample signatures, manual verification and the offline workflow.

### 2. Prepare the shared shell and local API

> Inspect lib/routes.ts, DashboardShell, existing UI primitives and the dashboard styles. Reuse navigation, headings, buttons, status labels and copy controls. Add a shared labeled code field only where both tools need it. Follow the responsive layouts in the UI plan. Configure and test the development API proxy. Stage each legacy URL rule with its matching page. Keep production configuration exportable.

Run these in separate terminals from the repository root after setup.

```bash
(cd packages/engine && node scripts/py.mjs -m kasauti.playground.dev)
```

```bash
bun run --cwd apps/kasauti dev
```

**Exit check.** Fetching `/api/playground/presets` via localhost:3000 returns the API response. A subsequent local request carries the session cookie. Opening port 8787 alone does not demonstrate Next.js integration.

### 3. Ship Verify first

> Extract the existing browser checks into dashboard/features/verify/ without changing their semantics. Add the server page and a client form for DSSE envelope JSON, SPKI PEM and optional content. Preserve sample loading, tampered sample, copy, clear, decoded statement, bindings and diagnostics. Separate signature validity, expiry and exact content match. Invalidate stale results on edit or reset. Keep pasted data in memory and render it as text. Build the offline archive from the same helpers. Replace the old public entry, retire unused scripts and styles after checking dependencies, and switch routes.verifier.

**Exit check.** Valid and tampered samples differ even if the signed sample has expired. Malformed input, unsupported WebCrypto, wrong key and whitespace-only content changes produce appropriate results. Verify manually with networking disabled and inspect requests for data leakage. Extract and open the offline bundle via file://.

### 4. Ship Playground

> Create dashboard/features/playground/ with a typed API client, draft state, scenario selector, JSON editor, baseline diff, verification result, repair actions, scope view and deployment timeline. Preserve the API base precedence of query override, config.js and same origin. Show off-origin destinations before submitting data. Keep credentials and Retry-After handling. Tie results to the active scenario and draft revision. Preserve preset and api on navigation. Replace the old public entry and switch routes.playground and demo. Keep the API and signing logic in Python.

| Check | Expected behavior |
| --- | --- |
| N1 and N2 | Reset and keyboard verification work. Applying a repair changes the draft and requires fresh verification. |
| S6 | Show authorized versus affected scope, targets and the two-mandate shortcut. Hide signing controls. |
| Tamper and AllAtOnce | Explicit deployment tests show the refusal stage. Never submit on page load, double-click or automatic retry. |
| Slow response, edit or Back | Late results cannot overwrite the newer draft or selection. |
| Invalid JSON, 400, 429, 503 or offline | Keep the draft, explain recovery and respect any retry countdown. |

**Exit check.** Test all four verdicts. A fresh deterministic N1 run blocks 37 of 2,000 requests. The fallback repair keeps 153 edits and passes another check. Never hardcode these numbers in the UI.

### 5. Verify navigation and the shipped artifact

> Audit landing actions, docs, dashboard links, mobile menu and 404 recovery for stale paths. Use canonical links internally. Test both original bookmarks and both canonical URLs by direct load, reload, Back and Forward on Next dev and the exported Lambda handler. Update local setup, API and offline instructions. Extend .github/workflows/ci.yml to build @kasauti/site alongside the existing @kasauti/web check. Add browser smoke tests against the exported site. Record any untested environment explicitly.

```bash
bun run --cwd apps/kasauti typecheck
bunx turbo run build --filter=@kasauti/site
(cd packages/engine && node scripts/py.mjs -m pytest tests/unit/test_playground_web.py tests/unit/test_playground_site.py tests/unit/test_export_sample.py)
```

The Python tests cover compatibility and hosting. Add independent assertions for the new React pages. Run targeted ESLint on changed files and the browser matrix from the UI plan.

- [ ] Both generated indexes exist under `apps/kasauti/out/`. Neither hand-written index remains under `apps/kasauti/public/`.
- [ ] No hydration errors, broken chunks, missing samples, duplicate shell, blocked bootstrap scripts or unexpected API destinations.
- [ ] Both themes work at 320, 390, 768, 1024 and 1440 px. Check keyboard focus, zoom, long hashes and live status announcements.
- [ ] Browser tests use local fixtures or isolated services. No live deployment occurs.
- [ ] Each route can be rolled back independently by reverting its page, desktop and mobile links, legacy rule and public file changes together.
