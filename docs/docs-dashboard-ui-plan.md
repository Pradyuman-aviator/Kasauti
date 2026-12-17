# Kasauti developer guide and dashboard redesign

**Goal** — A developer should be able to open the guide, reproduce a blocked change, explain the verdict, compare repairs and check deployment evidence without losing the selected scenario. The UI should keep the same meaning for every status and action throughout that journey.

**Scope** — The Next.js site in `apps/kasauti`, including its public tools. Redesign the guide and four dashboard routes. Apply the shared solid icon convention to every user-facing surface, including the landing page, 404, playground and verifier. Keep the existing URLs, evidence formats, theme choices and verification behavior.

## 1. Findings and priorities

Local Chromium review at 1366, 390 and 320 CSS pixels, using the current working tree.

| Priority | Finding | Completion check |
| --- | --- | --- |
| P0 | At 390px the docs show five links, a second compact contents indicator and a detached back arrow above the guide. The title starts about 380px down. | One contents control per breakpoint. The title, first instruction and demo action fit the first 390 × 844 viewport. |
| P0 | The evidence details table needs 695px inside 326px at 390px and 256px at 320px. Three 71px scenario buttons precede the result. | The active scenario, verdict and impact are visible together. Reading a reason takes no horizontal scrolling. |
| P0 | The overview scenario table needs 273px inside 256px at 320px. | Every scenario name, verdict and evidence link fits at 320px. |
| P0 | Docs and dashboard still reference static tool directory URLs that returned 404 locally. | Every demo and verifier link works in development and the static export. Preserve the N1 preset. |
| P0 | Navigation mixes filled Tabler, outline Tabler, Lucide and generated Fluid glyphs. The docs copy button measures 24px. | One solid icon system across the site. Standard action buttons measure 32px, including copy controls. |
| P1 | The dashboard duplicates destination lists. Some navigation and button styles are overridden in several places. | A single route definition supplies links, titles, icons and active states. Shared components own sizing. |
| P1 | The overview, guide and landing page describe the same run in different ways. | They derive the same counts, labels and outcomes from shared data. |

## 2. Shared design system

### Layout and typography

- Keep Inter for reading and Geist Mono for commands, paths, identifiers and measured values. Use tabular numbers in comparisons.
- Start with a 1200px maximum content width, 16px phone gutters, 24px tablet gutters and 32px desktop gutters. Center the docs article within a 65–72 character reading width.
- Use 32–36px page titles, 22–24px section headings, 16px guide text with 26px line height, 14px dashboard text and 12–13px metadata. Test actual wrapping at 200% zoom.
- Use a 4px spacing scale. Start with 8px between related controls, 16px inside groups, 24px between dashboard sections and 40px between guide topics.
- Keep the existing neutral paper, panel, ink and accent tokens. Use a subtle border and 12px radius for grouped evidence. Avoid nested cards. Let guide text and Anatomy figures sit directly on the page.
- Use the existing shadcn Button in `dashboard-ui/button.tsx`. Its default height is `h-8`. Use `size="icon"` for 32px square actions. Give adjacent phone controls extra spacing. Let long labels wrap onto another row without shrinking the control.
- Primary actions use the default variant. Secondary actions use outline. Use ghost for utility controls and ordinary links for reading navigation. Keep one prominent action per task.

### Solid icon system

Use the installed **Tabler Filled** set. The following exports were checked against the local package. Import individual components through a shared semantic map so future icon changes happen in one place.

| Purpose | Filled export |
| --- | --- |
| Brand | IconShieldCheckFilled |
| Overview | IconLayoutDashboardFilled |
| Evidence | IconFileCheckFilled |
| Benchmarks | IconReportAnalyticsFilled |
| AWS evidence | IconCloudFilled |
| Playground | IconFlaskFilled |
| Docs | IconBookFilled |
| Attestation verifier | IconShieldLockFilled |
| Open menu and close | IconMenu2Filled, IconXFilled |
| Collapse and expand | IconLayoutSidebarLeftCollapseFilled, IconLayoutSidebarLeftExpandFilled |
| Light, dark and system | IconSunFilled, IconMoonFilled, IconDeviceDesktopFilled |
| Copy and copied | IconCopyFilled, IconCopyCheckFilled |
| Pass, blocked and review | IconCircleCheckFilled, IconCircleXFilled, IconAlertTriangleFilled |
| Next, external and disclosure | IconCircleArrowRightFilled, IconCircleArrowUpRightFilled, IconChevronDownFilled |
| GitHub | IconBrandGithubFilled |

- Use 16px for inline actions, 18px for navigation and 20px for the brand. Check alignment at actual size. Use `currentColor` and consistent optical weight. Keep the same solid glyph for active and inactive states.
- Map provider-driven controls such as CodeBlock, Accordion and copy inputs through the existing icon provider. Supply a compatible adapter for icon slots. Leave generated source intact. Replace direct imports in page components, status panels, theme switcher, Sheet and 404 actions.
- For a missing filled glyph such as refresh, prefer a clear text label. If the action truly needs an icon, draw one approved solid SVG path. Never force a fill onto an outline icon.
- Use matching inline solid SVGs in static HTML tools and the favicon. Keep technical figures, chart marks and mechanical linework separate from UI icons.
- Hide decorative icons from assistive technology. Give icon-only actions accessible names and visible focus. Include text with every verdict. Add a scoped import check for new mixed icon usage and inspect rendered controls, including expanded, copied, loading and error states.

### Reuse before adding components

| Existing code | Change and consumers |
| --- | --- |
| `components/landing/shared.tsx` | Promote Brand and Action into shared UI. Use them in docs, landing, dashboard and 404. Keep marketing-specific sections local. |
| `components/landing/content.ts` and `dashboard-shell.tsx` | Extract shared routes with label, icon, group and destination type. Generate desktop, mobile and collapsed navigation from the same definitions. Keep product-specific ordering configurable. |
| `components/landing/interactions.tsx` | Reuse the public header for docs. Support a compact guide variant. Point public section anchors to /#workflow and /#benchmarks from other routes. |
| `dashboard-ui/button.tsx`, Sheet and Tabs | Standardize controls and mobile navigation. Preserve existing Base UI keyboard behavior and link semantics. |
| `components/ui/code-block.tsx`, TableOfContents and Accordion | Preserve copy feedback, scroll tracking and disclosures. Adjust icon slots, sizing and mobile visibility. |
| `dashboard/components/dashboard/evidence-ui.tsx` | Share VerdictBadge, EvidenceBadges and SourceLink across dashboard and docs. Add a consistent review state and human-readable labels. |
| `dashboard/features/evidence/scenarios.ts` and fixtures | Share scenario names and a typed summary function. Keep payment transitions and inventory effects as distinct data shapes. |
| `lib/benchmark-data.ts` and BenchmarkChart | Share totals, labels, percentage formatting and chart rendering with the landing page. Keep the full table and methodology in Benchmarks. |
| `components/landing/instrument.tsx` and `components/iso/` | Extract the reusable drawing from marketing controls for one optional guide example. Keep diagrams out of dense tables. |

Use native links for `/playground/index.html?preset=N1` and `/verify/index.html`. Use Next links for internal app routes. Separate the default playground URL from preset links. Run a route check across all consumers.

## 3. Developer guide

### Navigation and reading flow

Keep the existing five-topic guide and stable anchors. Avoid an extra sidebar or search service for five sections.

```text
Kasauti    Docs                              Theme   Dashboard
───────────────────────────────────────────────────────────────
On this page           Developer guide
01  Payment demo       Follow one configuration from replay
02  Verdicts           through verified deployment.
03  Repairs
04  Attestation        Start with the payment demo
05  AWS                [Open N1 demo]   Inspect evidence
                       Run locally                 [Copy]
                       bun run kasauti demo N1
                       Expected result   ● Blocked
```

- **Desktop** — One sticky 224px contents rail and one article. Track headings with the existing TableOfContents. Use a left indicator and stronger text for the current section. Remove the duplicate brand and detached dashboard link.
- **Tablet and phone** — Put a compact “On this page” disclosure below the introduction. Close it on selection and move focus to the chosen heading. Reserve sticky-header clearance for fragment links. Ensure hidden navigation cannot receive keyboard focus.
- **Reading experience** — Provide copyable heading links on focus and hover. Keep full URLs valid after refresh. Place one short next action at the end of each section. Retain a skip link.

### Topic-by-topic content

| Existing anchor | Reader task | UI and evidence |
| --- | --- | --- |
| first-run | Run N1 | Put the browser demo first. Offer the verified repository command in a copyable shell block. Identify the working directory and prerequisites. Show the expected blocked result below the action. |
| verdicts | Explain the decision | Show baseline v42, candidate v43 and the decline-to-approve transition. Show 37 of 2,000 requests for that rule. Explain the separate review-required transition. Link directly to N1. |
| repairs | Choose a repair | Compare fallback and velocity-limit reversions side by side, stacked on phones. Reverting both keeps 152 of 154 edits and passes. Each single revert requires review. Include the re-verification action and a link to the recorded result. |
| attestation | Check the proof | Show how to load valid and tampered samples. State both expected outcomes. Reuse status components and link to the browser verifier. Keep cryptographic detail expandable. |
| enforcement | Follow an AWS decision | Describe the broker check and independent AppConfig enforcement. Connect each step to recorded AWS evidence. Finish with the next practical action. |

**Anatomy treatment** — Reuse the repair instrument alongside the two recorded outcomes only if it helps readers connect the reverted edit to its result. Keep it unframed. Use a still first render, optional controls, a caption and a text equivalent. Drive the readout from the same selected option. Avoid autoplay and duplicate hero content.

## 4. Dashboard shell and navigation

- Keep Workspace and Tools groups. Use a 216–232px desktop sidebar, 64px collapsed rail, 56px top bar and a matching mobile Sheet. Put the current page name in one primary heading. Remove redundant breadcrumbs on shallow routes.
- Keep the active destination visible through a tinted row, stronger text and `aria-current`. Supply accessible names and focusable tooltips in collapsed mode. Retain the collapse preference across routes.
- At narrow widths, move navigation into the Sheet. Close on selection and Escape. Restore focus to the opener on dismissal. Place theme controls consistently and avoid duplicate keyboard stops.
- Use one PageHeader with a title, optional short context and an optional action. Let actions wrap beneath the heading on small screens.
- Review the current client-only shell and module-level window access. Isolate viewport and collapse behavior in client controls so the page title and body can render immediately. Confirm the static export still works.
- Retain focus styles, the content skip link, meaningful loading skeletons and error recovery. Keep existing results readable during refresh, and announce completion or failure.

## 5. Dashboard pages

### Overview — Can this change ship?

```text
Overview
N1 · Risky payment approvals          Blocked    Inspect evidence
v42 → v43                              Recorded simulated traffic

Replay impact                         Passing repair
37 / 2,000 requests                    152 / 154 edits kept
1.85% declined → approved              1 edit reverted

Recorded scenarios                    Verdict         Evidence
N1  Risky payment approvals            Blocked         Inspect
N2  Pricing unit slip                  Blocked         Inspect
S6  Empty cleanup selector             Blocked         Inspect
```

- Label the summary as the featured N1 scenario. Make the candidate verdict and passing repair visually distinct so the repair cannot be mistaken for deployment approval.
- Keep the proportional bar and retention figure. Show exact counts directly, avoid repeating them in legends and use one rounding policy. Remove hardcoded version and verdict text where fixtures supply it.
- Keep the desktop scenario table. At narrow widths, render the same records as compact rows with name, verdict and one labeled link. Avoid a second copy of data or multiple active links per row.
- Keep Inspect evidence primary and Try the change secondary. Preserve the selected scenario in the URL.

### Evidence — Why was the change blocked?

- Use a compact scenario list on wide screens and one labeled chooser on phones. Preserve N1, N2 and S6 deep links. Test changing scenarios, reloading and browser history.
- Put the human-readable consequence first. For N1, show “37 of 2,000 requests changed from decline to approve.” Put machine rule IDs, run ID, versions and JSON in a secondary details area with copy actions.
- Keep the primary blocking reason visible. Group additional reasons by effect. Preserve raw data and warn against adding overlapping counts.
- Render verification reasons as a semantic table on wide screens and labeled definition lists on narrow screens. Each reason retains kind, field or rule, transition, measured count and effect. Wrap technical keys and separate long values from labels.
- Show the actual reverted field, retained edits and result for every repair. Make review required a distinct state. Keep a clear empty state when no repairs are recorded.
- For S6, keep the blocked selector and passing control on one inventory scale. Display effect and denominator beside each bar. Preserve zero values and identify unavailable data explicitly.
- Test failed fetches, retry, refresh, empty reasons, long rule names and copy confirmation. Avoid showing a stale verdict under a newly selected scenario.

### Benchmarks — What trade-off does each gate make?

- Start with the question and dataset scope. Separate the development comparison from stress results and preserve the seed and methodology link.
- Keep the existing grouped horizontal Recharts bars with a shared 0–100% axis. Label harmful changes blocked as higher is better and harmless changes blocked as lower is better.
- Show counts and percentages together in accessible details. For Kasauti, 42/42 and 8/98 have different denominators. Retain the exact table and provide text independent of hover.
- Use strong neutral contrast, distinguish series by order and labels, and highlight Kasauti once. Check long method names and the 100% endpoint at 320px. Use stacked rows if labels collide.
- Keep separate stress-run totals and explain what each denominator represents. Avoid date selectors, fabricated time series and decorative charts.

### AWS evidence — What was deployed or refused?

- Convert the existing ordered event list into a compact vertical timeline. Keep the recorded date, region and simulated-input disclosure together.
- Preserve baseline deployed, candidate blocked, corrective repair deployed and tampered deployment refused in order. Pair a solid status icon with text. Do not imply a live AWS connection.
- Each event gets an outcome, a short reason and a descriptive source link. Put long identifiers in expandable details only where the record supplies them.
- Link to the guide’s enforcement section and the attestation verifier. Keep the timeline linear on mobile without horizontal connectors or nested panels.

## 6. Delivery sequence

| Phase | Work | Exit condition |
| --- | --- | --- |
| 1. Baseline and routes | Save screenshots and route results. Centralize destinations, static tool paths and labels. | All primary links return the intended pages and preserve presets. |
| 2. Shared UI | Implement the filled icon map, shared Brand, actions, theme controls and verdict variants. Inventory direct and provider-driven icons. | All visible icons covered in both themes, including menu and copy states. |
| 3. Guide | Replace duplicate navigation, adjust typography, improve five topics and test heading links. | One keyboard-accessible contents control and a complete N1 walkthrough. |
| 4. Dashboard shell and evidence | Consolidate navigation, responsive details, scenario selection and repair outcomes. | N1, N2 and S6 remain readable at 320px with correct verdicts. |
| 5. Overview, benchmarks and AWS | Share summaries and chart formatting, simplify tables, add event timeline. | Counts agree across routes and every source is reachable. |
| 6. Review and release | Verify visual consistency, route behavior, keyboard support, data parity, build and performance. | Capture before/after findings and document unresolved issues. |

## 7. Acceptance checklist

- [ ] Test 320, 375, 390, 768, 1024, 1280, 1440 and 1920px in both themes. Include 200% zoom, long names and reduced motion.
- [ ] No page overflow. No sideways reading for primary evidence or scenario comparisons. Deliberate code scrolling remains keyboard accessible.
- [ ] Verify all docs anchors from a cold load, on scroll and on back navigation. Confirm that copy actions give visible and announced feedback.
- [ ] Follow the guide through N1, all repair options, valid and tampered verification and AWS records. Check all navigation destinations in development and the exported site.
- [ ] Test all dashboard scenarios, refresh, errors, focus return, collapsed navigation and mobile sheets with keyboard and touch.
- [ ] Check normal text contrast at 4.5:1 and meaningful graphics and controls at 3:1. Verify status interpretation without color. Run axe and manual focus checks.
- [ ] Confirm solid glyphs across default, active, hover, pressed, copied, disabled and error states. No icon-only action lacks a name.
- [ ] Compare displayed counts against fixtures and benchmark sources. Confirm 152/154 renders as 98.7% to one decimal. Preserve simulation labels.
- [ ] Run TypeScript, targeted ESLint, production export and browser regression checks. Measure docs and dashboard separately with the same compressed server and profile. Aim for LCP under 2.5s and CLS under 0.1. Report measured results and environment.
- [ ] Inspect shipped JS. Keep Recharts out of guide routes, import only needed glyphs and avoid continuously running animation loops.

## Design references and skills

- [Documentation by mcollina](https://www.skills.sh/mcollina/skills/documentation) informed the task-first tutorial and separation of instructions from reference detail.
- [KPI dashboard design](https://skills.sh/wshobson/agents/kpi-dashboard-design) informed the order of verdict, consequence, action and drill-down.
- [Impeccable Adapt](https://skills.sh/pbakaus/impeccable/adapt) informed the mobile navigation, scenario chooser and table alternatives.
- [Impeccable Audit](https://skills.sh/pbakaus/impeccable/audit) informed the cross-theme accessibility and performance review.
- Local shadcn and Anatomy skills guide component reuse and the optional repair illustration. The installed Tabler package supplies the solid glyphs.
