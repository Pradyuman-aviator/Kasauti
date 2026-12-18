# Kasauti Anatomy diagram animation plan

**Goal** — A visitor can follow one recorded configuration change from a blocked replay through a specific repair to a passing recheck. Each movement should answer a question about the evidence. Keep the current isometric drawings and controls.

Use the local Anatomy skill for projection, alignment, depth and physical contact. Apply Emil Kowalski’s [Improve Animations](https://github.com/emilkowalski/skills/blob/main/skills/improve-animations/SKILL.md) to prioritize existing behavior, [Choreograph](https://github.com/emilkowalski/skills/blob/main/skills/choreograph/SKILL.md) to coordinate the moving parts, and [Review Animations](https://github.com/emilkowalski/skills/blob/main/skills/review-animations/SKILL.md) for the final review. The timings below are proposed Kasauti defaults to test.

## 1. Fix what the drawings communicate

All code paths below start in [apps/kasauti](../apps/kasauti/). Use [the recorded N1 run](../apps/kasauti/public/data/n1.json) as the source of counts, repairs and verdicts. No network requests or deployment actions belong in these illustrations.

| Priority | Surface | Current behavior | Proposed change |
| --- | --- | --- | --- |
| P0 | Homepage hero in `components/landing/flow-diagram.tsx` | Carriage, needle, pin and stamp start together with 500–700 ms transitions. The stamp rises on Verify. | Make the carriage lead. Lift the selected pin when the carriage reaches repair. Engage the stamp after arrival and only for the passing recheck. |
| P0 | Homepage and developer guide in `replay-diff-panel.tsx` | All repairs pass the same boolean to `instrument.tsx`. Switching options leaves the same pin raised. | Map each reverted field to a distinct pin. Reverting both edits lifts both pins and shows PASS with 152 edits retained. Either single edit shows REVIEW_REQUIRED with 153 edits retained. Reset reseats both pins and restores BLOCKED. |
| P1 | Request comparison in `request-trace-table.tsx` | Needle and carriage move independently. | Link needle deflection to the selected outcome. Label 37 declines changed to approvals as BLOCKED and 185 step-ups changed to approvals as REVIEW_REQUIRED. The dial indicates the verdict category. |
| P1 | Deployment latch in `stage2-gate-panel.tsx` | Both refusal controls share a 500 ms latch transition. | Close quickly on either violation. Keep the latch closed when the reason changes. Reopen only when both controls are clear. |
| P2 | 404 drawer in `components/iso/missing-file.tsx` | A 500 ms drawer toggle. | Shorten the slide, preserve its runner direction and leave the recovery links stationary. Ship separately. |

The hero illustrates **re-verification**. Label the stamp as a passing check. A PASS alone cannot establish signing or deployment. Keep the separate Stage 2 example independent. Leave the static Open Graph image, dashboard charts and unused experiments outside this change.

## 2. Timeline

Each row starts at the indicated offset from its own user action. Show the selected button, recorded caption and accessible status immediately. The mechanism illustrates the selection. Load the initial Replay pose fully drawn, with no autoplay or idle loop.

| Action and element | Role | Start | Duration | Motion and relationship |
| --- | --- | ---: | ---: | --- |
| Replay → Repair, carriage | Lead | 0 ms | 240 ms | Travel down the rail toward the repair station. |
| Dial needle | Support | 60 ms | 160 ms | Rotate around its spindle as the carriage approaches. |
| Both repair pins | Result | 175 ms | 135 ms | Clear the guide vertically while retained pins stay seated. |
| Repair → Verify, carriage | Lead | 0 ms | 230 ms | Move to the verification station with the pin still raised. |
| Stamp | Result | 210 ms | 110 ms | Descend onto the pad and hold. Switch the indicator on at contact. |
| Verify → Repair, stamp | Lead | 0 ms | 90 ms | Release before the carriage leaves. Remove the indicator immediately. |
| Returning carriage | Support | 90 ms | 210 ms | Return to the selected station. Reseat the pin only when returning to Replay. |
| Compare requests, carriage and dial | Coupled | 0 / 45 ms | 210 / 150 ms | Move and settle into the selected category together. |
| Change repair, old and new pins | Coupled | 0 / 65 ms | 120 / 145 ms | Lower the old pin and lift the newly selected one. Reset only lowers. |
| Refuse / allow, latch | Lead | 0 ms | 125 / 190 ms | Close decisively. Open with gentle deceleration. |
| 404 drawer | Lead | 0 ms | 200 ms | Slide along the cabinet rails with a hard stop. |

**Direct jumps.** Replay → Verify uses one continuous 300 ms carriage move. Lift the pin as it passes the repair station, then lower the stamp for 110 ms once the carriage arrives. Verify → Replay releases first and travels straight back. Skip intermediate announcements. Repeated selection of the current stage does nothing.

**Keep still.** The base and rails establish coordinates. The gantry supports the stamp. Retained edit pins show what survived repair. Captions and controls stay in place so readers can compare results without chasing text. Reserve enough caption height for wrapped mobile labels.

## 3. Implementation order

1. **Record and model.** Capture the existing controls on `/`, `/docs/` and a missing URL. Add a pure pose mapping near `components/iso/iso-math.ts`. Derive the passing repair from the recorded verdict and reverted path. Handle a missing passing option without showing a successful stamp. Keep the hero’s selected stage separate from transient motion progress.
2. **Correct geometry first.** In `rig-verify-seal.tsx`, the stamp bottom is at z=56 and the pad top is at z=42. The projection subtracts z, so contact requires a positive 14-unit screen-y displacement. Derive travel from the two surfaces with `iso()`. Check that the shaft stays attached and passes behind the gantry. Verify the carriage’s rail axis, needle pivot, pin guides and latch clearance at both endpoints and halfway.
3. **Share behavior.** Give the repair instrument a typed field selection instead of a boolean. Keep the existing shared renderers for both sizes. Separate static placement transforms from moving child groups. Use local CSS transitions for reversible, single-part actions. Start with `cubic-bezier(.22,1,.36,1)` for settling and a smooth ease-in-out for rail travel. Avoid bounce at hard contact.
4. **Coordinate the hero.** Use the existing Motion dependency only where coordinated interruption needs it. Animate SVG group transforms from the current visual position. On a new selection, stop the old sequence, invalidate its pending callbacks and retarget the visible parts. Keep one owner per transform. Reset on unmount. Avoid per-frame React state, unbounded timers and full SVG redraws.
5. **Protect access.** Retain native buttons, keyboard focus, pressed states and one polite status per figure. Use immediate final poses for keyboard activation and reduced motion. Handle preference changes mid-flight by cancelling playback and committing the selected pose. Keep the existing CSS fallback, including on the 404 route. SVGs remain decorative where captions carry the meaning.

## 4. Prompt sequence for implementation

Use these in order. Pass the changed paths, observed results and unresolved issues from each step into the next. Ask for concise evidence with each decision.

1. **Audit** — “Trace every mounted Anatomy figure to its controls, data and transforms. Record the original poses and find physical or semantic mismatches. Return a prioritized table with reproduction steps. Leave the code unchanged.”
2. **Geometry** — “Use Anatomy projection and the recorded N1 fixture to implement the pose mapping and repair identities. Correct the press direction. Test both endpoints and the midpoint. Show the three hero states side by side before adding timing.”
3. **Choreography** — “Apply the timeline to the hero. Make every transition reversible, including direct jumps and rapid retargeting. Preserve the selected verdict, stable layout and keyboard behavior. Return a short recording and a timing table.”
4. **Reuse** — “Apply the same motion rules to the comparison, repair and latch controls. Check the shared repair component inside the developer guide. Keep the 404 drawer in its own small change. Avoid unrelated visual changes.”
5. **Review** — “Review recordings at normal speed and quarter speed. Interrupt each action halfway. Check physical contact, verdict consistency, responsive behavior, reduced motion and performance. Report each issue by file, visible symptom, severity, fix and retest outcome.”

## 5. Release checks and feel review

- [ ] Exercise all six directed hero transitions. Rapidly select Replay → Verify → Repair within 150 ms. The final caption and pin must show Repair, with no delayed pass light.
- [ ] Scrub the last frames of the stamp descent. Check for a floating gap, overlap, premature light or a shaft crossing the gantry. Scrub a repair swap to confirm the two pins are visually distinguishable.
- [ ] Check all three repairs and Reset on the homepage and in the guide. Test all four combinations of the refusal toggles. Keep the latch closed when either violation remains.
- [ ] Test mouse, touch and keyboard at 320, 390, 768 and 1440 px in both themes. With reduced motion enabled, verify the final pose immediately and no lingering animations.
- [ ] Capture a performance trace with CPU throttling. Check for layout shifts, repeated paints outside the SVG and React commits on every frame. Inspect a small screen at normal speed to confirm each action remains legible.
- [ ] Run pose tests, targeted ESLint, `bun run --cwd apps/kasauti typecheck` and `bun run --cwd apps/kasauti build`. Repeat the interaction checks on the static export.

**First delivery** — Review the hero and three repair choices together before tuning the secondary figures. The key test is whether a viewer can tell which edits were reverted and why only one repair earns a passing check.
