# Kasauti playground and verifier migration

**Goal** - Make both tools native Next.js pages inside the existing dashboard. A visitor should be able to open the payment demo, run a verification, apply a repair and inspect signed evidence without learning a second interface.

## 1. Architecture and routing

| Current entry | Next.js App Router page | Public URL |
| --- | --- | --- |
| apps/kasauti/public/playground/index.html | app/(dashboard)/playground/page.tsx | /playground/ |
| apps/kasauti/public/verify/index.html | app/(dashboard)/verify/page.tsx | /verify/ |

Paths below are relative to apps/kasauti unless specified. The existing route group supplies DashboardShell, sidebar, mobile Sheet, theme controls and the skip link. Give each page its own metadata and server-rendered introduction. Keep browser state, clipboard, WebCrypto and API calls in focused client components. Put query-dependent controls inside a Suspense boundary for static generation.

- Keep output export and trailing slashes. The repository's packages/infra/build.py already packages apps/kasauti/out by default. Do not add a server runtime for these pages.
- Move each public index out of its conflicting path in the same change that adds its route. The build must generate exactly one index.html in each output directory. Retain independently addressed files under /verify/sample/ and /playground/config.js.
- Change lib/routes.ts, shared Action, dashboard links, docs, landing CTAs and 404 recovery links as appropriate. Use Next Link within the app. Preserve preset and api query parameters across scenario changes, reload and browser history.
- Check old /playground/index.html?preset=N1 and /verify/index.html bookmarks on the exported host. In development, support explicit index.html URLs through a development-only redirect if needed. Do not emit duplicate static files. Verify the real host serves /_next assets, route data and sample files with correct types.
- Preserve the verifier's existing file:// workflow as a separate downloadable offline bundle. Package the standalone HTML, script, theme, CSS and sample assets with their relative paths intact. Test with networking disabled. Document the offline entry and avoid maintaining two independent copies of verification logic.
- The Python development server and existing engine web tests resolve apps/kasauti through packages/engine/kasauti/paths.py. Keep that compatibility path intact. Add browser tests against apps/kasauti and its export. Document a local workflow where the exported site and API share an origin, or configure a development-only local proxy for /api/playground. Confirm the session cookie round trip.

## 2. Shared UI

Reuse existing components first. Keep styles scoped to the tools and move only repeated patterns into shared files.

| Existing component or module | Application |
| --- | --- |
| DashboardShell, PageHeader | One title, concise context and a single utility action per tool |
| dashboard-ui Button, Card, Tabs, Sheet, Alert and Skeleton | Default 32px actions, editor views, mobile controls and recoverable states |
| components/shared CopyButton, Action and RepairList | Copy identifiers, navigate and compare recorded outcomes. Extend RepairList with an optional action slot for the playground's applicable repairs. |
| VerdictBadge, EvidenceBadges and load-state | Share outcome labels and icons. Add explicit inconclusive, invalid and pending treatments instead of treating them as blocked. |
| lib/icons.ts, lib/routes.ts and public/kasauti-theme.css | Filled icons, canonical routes and neutral themes |
| New CodeField | Label, monospaced textarea, copy control, optional line numbers, inline error and accessible description |
| New ResultSummary and detail rows | Outcome, explanation, next action, expandable technical details and wrapping hashes |

Use white and neutral variables exclusively, including focus, selection, validation, diff markers, chart fills and pending states. Keep h-8 shadcn actions and solid Tabler icons. Use text, weight, borders and symbols for meaning. Use ordinary hyphens in copy. Avoid gradient panels, extra icons, duplicate headers and decorative diagrams. The editor and results should receive the most space.

## 3. Playground

**Primary question** - What changes if I deploy this configuration?

```text
Playground                                          Read guide
Measured on simulated traffic
Scenario [N1 - Risky payment approvals v]       Reset scenario

Candidate configuration                     Verification
[Edit JSON] [Diff vs baseline]                Blocked
                                             37 of 2,000 requests
{ ... editable configuration ... }           Reasons and examples
                                             Repair options
Ctrl / Cmd + Enter           [Verify]         [Apply repair]

Deployment test                 Strategy    Tamper    [Sign & deploy]
Verification > Attestation > Broker > Stage 2 > Outcome
```

The example result is the recorded N1 case. On load, show a ready state until the engine returns a response.

1. **Scenario** - Offer N1, N2, S6, Tamper and AllAtOnce in a single selector. Show the selected scenario's expected outcome and hint separately from measured results. Keep API preset IDs and the original candidate for reset.
2. **Editor** - Preserve line numbers, edit and baseline diff tabs, changed paths, editor statistics, reset and Ctrl/Cmd+Enter. Use a native textarea first. Mark additions, removals and replacements with words or symbols. Validate JSON before sending. Focus the invalid input and keep the draft.
3. **Verification** - Start with the verdict and affected count. Group reasons by effect, with optional example IDs and raw response details. Keep PASS, REVIEW_REQUIRED, BLOCKED and INCONCLUSIVE distinct. Handle zero and missing values separately. Never add overlapping counts.
4. **Repair** - Show the reverted fields, retained edits and server verdict. Applying a repair populates the editor with the returned candidate. Mark prior results stale until verification runs again. Never substitute the recorded dashboard N1 fixture for an edited candidate.
5. **Scope** - For S6 replace payment and signing controls with Check scope. Compare authorized and affected counts on a common inventory scale, include example targets and digest, and preserve the two-mandate shortcut.
6. **Deployment** - Retain strategy and tamper controls, stage-by-stage outcome and attestation. Allow the intentional refusal scenarios. Only an explicit Sign & deploy action may submit deployment. Show server re-verification and distinguish a refusal from a transport failure. Do not auto-retry deployment.

### Data and state

- Extract a typed client for GET /presets and POST /verify, /scope and /deploy under /api/playground. Preserve request bodies, credentials, supported API base configuration and the Retry-After behavior. Keep secrets out of the client.
- Preserve the existing precedence of query override, runtime config and same-origin default. Display the resolved destination when an override points off origin. Avoid silently submitting a draft to an unfamiliar host. Preserve existing deployment-origin restrictions and test allowed configurations.
- Use a reducer or focused hook for preset, draft, view, request state and outcome. Tie responses to the preset and draft revision. Ignore obsolete responses and prevent duplicate submissions. Changing rollout controls invalidates only affected results.
- Cover loading, invalid input, connection failure, invalid responses, 400, 429 with countdown and 503. Keep input recoverable. Distinguish an unavailable engine from a real verification refusal.
- Review the standalone page's content security policy against the exported Next.js assets. Test the actual hosting headers, inline bootstrap and allowed connections. Render untrusted JSON and errors as text.

## 4. Attestation verifier

**Primary question** - Is this signature valid for the supplied key and does this configuration match?

```text
Verify attestation                              Read guide
Checked locally in your browser
[Load sample] [Load tampered sample]                 Clear

DSSE envelope JSON                        Public key - SPKI PEM
[Paste envelope                  ]        [Paste key             ]
                                                        [Verify]

Signature result           Expiry                Content match
Attestation bindings                                     Copy
Optional configuration content check
Decoded statement and technical details
```

1. **Inputs** - Clearly label both fields. Keep sample loading, tampered sample, manual paste, clear and verify actions. Show concise format errors next to the relevant field. Load sample files only on request.
2. **Privacy** - Pasted values stay in browser memory. No verification API, telemetry payload, URL query, local storage or console logging of pasted values. Keep downloaded sample requests separate from manual verification.
3. **Verification** - Extract and reuse the current WebCrypto behavior. Preserve DSSE byte encoding, key import, signature format conversion, signature selection, payload and statement type checks, and error handling. Use the same signed and tampered fixture bytes. Do not regenerate or change them as part of the UI migration.
4. **Results** - Show signature validity, expiry and optional content match independently. A valid signature is separate from key trust and deployment authorization. Label unverified decoded content clearly. Explain missing WebCrypto support and malformed inputs.
5. **Bindings** - Show subject, digest, environment, policy, versions, rollout strategy, purpose, verdict and timestamps in labeled rows. Long hashes wrap with a copy button for the full value. Keep the decoded statement and crypto diagnostics expandable.
6. **Content check** - Preserve the raw text used for the digest, including whitespace. Include sample content, check and clear actions. Invalidate stale results when inputs change and ignore obsolete async completions.

## 5. Responsive behavior

| Width | Playground | Verifier |
| --- | --- | --- |
| Wide desktop | Editor and results side by side, deployment below | Two input columns and full-width result |
| Tablet | Stack when the editor or results would be cramped by the sidebar | Give the envelope priority and stack the key if needed |
| Phone | Selector, editor, Verify, result, repair and deployment in reading order | Sample actions, envelope, key, Verify, status and binding rows |

Use the available content width rather than assuming a fixed sidebar. Keep scrolling inside code fields where needed. Wrap metadata and long IDs. Do not obscure actions with sticky controls or the on-screen keyboard. Preserve keyboard focus, labels, live status announcements and reduced motion.

## 6. Delivery order and acceptance tests

| Phase | Work | Exit check |
| --- | --- | --- |
| 1 | Capture existing tool behavior and sample outputs, inspect host paths and local API | Baseline cases reproducible and offline asset paths recorded |
| 2 | Extract reusable components, API contracts and browser verification helpers | Existing engine tests and new helper parity checks pass |
| 3 | Migrate the verifier first, including sample and offline compatibility | Valid, tampered, malformed, expired and mismatched content cases are distinguishable. No pasted values leave the browser. |
| 4 | Migrate playground editor, verification, scope, repair and deployment UI | All five presets work. Stale requests cannot overwrite edits. Refusals remain inspectable. |
| 5 | Switch shared links and remove superseded public entry files | Clean URLs, old exported bookmarks, query parameters, navigation and refresh work |
| 6 | Check production export, documentation and accessibility | No asset collisions, missing static files, mixed icons, unintended colors or page overflow |

Run TypeScript, targeted ESLint, the engine's existing playground and export-sample suites, and a Next.js production export. Test both development and exported builds at 320, 390, 768, 1024 and 1440px in both themes. Include keyboard-only operation, zoom, copy feedback, browser history, API outages and repeat clicks. Exercise deployment outcomes with test doubles or an isolated local test service. Do not trigger a live deployment from UI tests.

Update the guide, tool READMEs and CI browser coverage with the canonical routes, API setup and offline instructions. Ship the two routes independently once each meets its checks.
