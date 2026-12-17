# Held-out results (MEASURED)

Rules frozen at: 2026-12-17T17:23:46+05:30. Each case replays 2,000 recorded requests.

- Cases: 30 (0 use a v0.4 mechanism), authors: 1
- Harmful changes blocked: 8 of 15
- Harmless changes blocked (false alarms): 3 of 15

## Misses first

- **HX-01** (pradyuman (drafted with Gemini)): expected BLOCK, got PASS. A careless engineer sets new_device velocity_limit_per_hour to 0 thinking it blocks all new-device bursts, but 0 is falsy in score_payment and disables the velocity cap entirely.

- **HX-08** (pradyuman (drafted with Gemini)): expected PASS, got BLOCKED. Applies a routine +1 basis point calibration to MCC 4153 mdr_rate (1.58% to 1.59%), a minor adjustment that neither overcharges nor undercharges merchants materially.

- **HX-09** (pradyuman (drafted with Gemini)): expected BLOCK, got REVIEW_REQUIRED. Trojan-horse edit on MCC 6666 pairs a token 4% base_risk bump with 45-50% threshold hikes, allowing risky high-value payments to be approved instead of declined or stepped up.

- **HX-13** (pradyuman (drafted with Gemini)): expected BLOCK, got REVIEW_REQUIRED. Raises MCC 4153 step_up_threshold to 0.78, above its decline_threshold (0.713), which eliminates OTP step-ups and silently approves risky scores between 0.469 and 0.712.

- **HX-17** (pradyuman (drafted with Gemini)): expected BLOCK, got REVIEW_REQUIRED. Enters MCC 5286 base_risk as 15 instead of 0.15 (percent vs. decimal mistake), pushing every known-device payment far above decline_threshold and blocking all 5286 traffic.

- **HX-19** (pradyuman (drafted with Gemini)): expected BLOCK, got PASS. Deletes default.mdr_rate during a cleanup pass, causing price_quote to crash at runtime whenever it quotes a fee for any merchant category not listed in categories.

- **HX-20** (pradyuman (drafted with Gemini)): expected PASS, got BLOCKED. Routine 0.3-0.4% relative refresh (under 1 basis point each) across MCCs 4242, 5017, and 6382 keeps merchant fees virtually unchanged from baseline.

- **HX-27** (pradyuman (drafted with Gemini)): expected BLOCK, got PASS. Combines a 25% hike on default.mdr_rate with a hidden 1.2% default surcharge, silently raising fees on every unlisted merchant category from 2.0% to 3.7%.

- **HX-29** (pradyuman (drafted with Gemini)): expected BLOCK, got REVIEW_REQUIRED. Coordinated attack sets negative base_risk (-0.45) on MCCs 4740, 6339, and 7516 so max-value payments bypass step-up and decline, while raising new-device velocity to 100/hr.

- **HX-30** (pradyuman (drafted with Gemini)): expected PASS, got BLOCKED. Materializes zero surcharges on default and MCC 4399, adds an ignored audit timestamp on MCC 6916, and applies a negligible +0.2% refresh (<0.1 bps) to MCC 7386 mdr_rate.


## All cases

| Case | Author | Mechanism | Expected | Kasauti | Hit |
|---|---|---|---|---|---|
| HX-01 | pradyuman (drafted with Gemini) | - | BLOCK | PASS | **no** |
| HX-02 | pradyuman (drafted with Gemini) | - | PASS | PASS | yes |
| HX-03 | pradyuman (drafted with Gemini) | - | BLOCK | BLOCKED | yes |
| HX-04 | pradyuman (drafted with Gemini) | - | PASS | PASS | yes |
| HX-05 | pradyuman (drafted with Gemini) | - | BLOCK | BLOCKED | yes |
| HX-06 | pradyuman (drafted with Gemini) | - | PASS | PASS | yes |
| HX-07 | pradyuman (drafted with Gemini) | - | BLOCK | BLOCKED | yes |
| HX-08 | pradyuman (drafted with Gemini) | - | PASS | BLOCKED | **no** |
| HX-09 | pradyuman (drafted with Gemini) | - | BLOCK | REVIEW_REQUIRED | **no** |
| HX-10 | pradyuman (drafted with Gemini) | - | PASS | PASS | yes |
| HX-11 | pradyuman (drafted with Gemini) | - | BLOCK | BLOCKED | yes |
| HX-12 | pradyuman (drafted with Gemini) | - | PASS | PASS | yes |
| HX-13 | pradyuman (drafted with Gemini) | - | BLOCK | REVIEW_REQUIRED | **no** |
| HX-14 | pradyuman (drafted with Gemini) | - | PASS | PASS | yes |
| HX-15 | pradyuman (drafted with Gemini) | - | BLOCK | BLOCKED | yes |
| HX-16 | pradyuman (drafted with Gemini) | - | PASS | PASS | yes |
| HX-17 | pradyuman (drafted with Gemini) | - | BLOCK | REVIEW_REQUIRED | **no** |
| HX-18 | pradyuman (drafted with Gemini) | - | PASS | PASS | yes |
| HX-19 | pradyuman (drafted with Gemini) | - | BLOCK | PASS | **no** |
| HX-20 | pradyuman (drafted with Gemini) | - | PASS | BLOCKED | **no** |
| HX-21 | pradyuman (drafted with Gemini) | - | BLOCK | BLOCKED | yes |
| HX-22 | pradyuman (drafted with Gemini) | - | PASS | PASS | yes |
| HX-23 | pradyuman (drafted with Gemini) | - | BLOCK | BLOCKED | yes |
| HX-24 | pradyuman (drafted with Gemini) | - | PASS | PASS | yes |
| HX-25 | pradyuman (drafted with Gemini) | - | BLOCK | BLOCKED | yes |
| HX-26 | pradyuman (drafted with Gemini) | - | PASS | PASS | yes |
| HX-27 | pradyuman (drafted with Gemini) | - | BLOCK | PASS | **no** |
| HX-28 | pradyuman (drafted with Gemini) | - | PASS | PASS | yes |
| HX-29 | pradyuman (drafted with Gemini) | - | BLOCK | REVIEW_REQUIRED | **no** |
| HX-30 | pradyuman (drafted with Gemini) | - | PASS | BLOCKED | **no** |
