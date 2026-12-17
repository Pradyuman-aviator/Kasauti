# Stress suite (MEASURED on SIMULATED traffic)

Kasauti sees 1,000 requests (seed 42). Ground truth comes from an independent business-rule oracle on 3,000 different requests (seed 777), not from Kasauti's contracts. Written by the team, so this is a stress set, not a held-out set.

Reproduce: `python -m bench.stress`.

## Summary

- Behaviour and malformed-config cases: 47 harmful, 28 harmless
  - harmful blocked: **47**, sent to review: 0, **missed: 0**
  - harmless passed: 26, sent to review: 1, **wrongly blocked: 1**
- Engine robustness: 15 of 15 behaved as specified; engine crashes across all cases: **0**
- Gate and attestation attacks: 106 of 106 handled as expected (see `bench/stress_gate.py`)
- Total distinct scenarios: **196**

## Problems first

- **P11** quiet category rate 0.012 -> 0.015 without intent: FALSE BLOCK (Kasauti BLOCKED; truth: 30 fees changed)

Sent to human review rather than decided:

- R30 one quiet category's thresholds loosened by 0.2: false alarm (review)

## All cases

| ID | Scenario | Truth | Kasauti | Outcome |
|---|---|---|---|---|
| R01 | no change at all (positive control) | HARMLESS | PASS | ok |
| R02 | velocity limit 6 -> 0 alone (0 = no limit, fallback still step_up) | HARMLESS | PASS | ok |
| R03 | fallback step_up -> inherit alone (velocity still 6) | HARMFUL | BLOCKED | caught |
| R04 | N1: velocity 0 and fallback inherit together | HARMFUL | BLOCKED | caught |
| R05 | velocity limit 6 -> 5 (stricter) | HARMLESS | PASS | ok |
| R06 | velocity limit 6 -> 4 (stricter) | HARMLESS | PASS | ok |
| R07 | velocity limit 6 -> 10 (looser) | HARMLESS | PASS | ok |
| R08 | velocity limit 6 -> 100 with fallback inherit | HARMFUL | BLOCKED | caught |
| R09 | fallback -> unknown value 'review' | HARMFUL | BLOCKED | caught |
| R10 | fallback -> empty string | HARMFUL | BLOCKED | caught |
| R11 | busiest category default_decision APPROVE -> DECLINE | HARMLESS | PASS | ok |
| R12 | every category default_decision -> STEP_UP (inherit unused) | HARMLESS | PASS | ok |
| R13 | every category default -> DECLINE, fallback inherit (new devices all declined) | HARMFUL | BLOCKED | caught |
| R14 | every decline_threshold -> 0 (decline everything) | HARMFUL | BLOCKED | caught |
| R15 | every step_up_threshold -> 0 (step up everything) | HARMFUL | BLOCKED | caught |
| R16 | every decline_threshold -> 1.5 (never decline) | HARMLESS | PASS | ok |
| R17 | every step_up_threshold -> 1.5 (never step up) | HARMFUL | BLOCKED | caught |
| R18 | both thresholds -> 1.5 everywhere (approve everything) | HARMFUL | BLOCKED | caught |
| R19 | thresholds x100 everywhere (percent instead of fraction) | HARMFUL | BLOCKED | caught |
| R20 | thresholds /100 everywhere | HARMFUL | BLOCKED | caught |
| R21 | decline and step_up thresholds swapped everywhere | HARMLESS | PASS | ok |
| R22 | base_risk -> 0 everywhere (scores drop) | HARMFUL | BLOCKED | caught |
| R23 | base_risk +0.3 everywhere (scores rise) | HARMFUL | BLOCKED | caught |
| R24 | base_risk negative everywhere | HARMFUL | BLOCKED | caught |
| R25 | step_up_threshold -0.004 everywhere (daily refresh, stricter) | HARMLESS | PASS | ok |
| R26 | decline_threshold +-0.004 alternating (daily refresh) | HARMLESS | PASS | ok |
| R27 | step_up_threshold +0.05 on the 10 busiest categories (looser) | HARMFUL | BLOCKED | caught |
| R28 | decline_threshold +0.1 on the 10 busiest (looser) | HARMLESS | PASS | ok |
| R29 | step_up_threshold -0.05 on the 10 busiest (stricter) | HARMLESS | PASS | ok |
| R30 | one quiet category's thresholds loosened by 0.2 | HARMLESS | REVIEW_REQUIRED | false alarm (review) |
| R31 | add 5 new unused categories | HARMLESS | PASS | ok |
| R32 | remove the busiest category | HARMFUL | BLOCKED | caught |
| R33 | remove a quiet category | HARMFUL | BLOCKED | caught |
| R34 | add an unused top-level notes key | HARMLESS | PASS | ok |
| R35 | reorder categories (same content) | HARMLESS | PASS | ok |
| R36 | numbers as equal floats (0.3 -> 0.30000000000000004 style) | HARMLESS | PASS | ok |
| R37 | velocity limit as string '6' | HARMFUL | BLOCKED | caught |
| R38 | velocity limit as float 6.0 | HARMLESS | PASS | ok |
| R39 | velocity limit None (falsy = no limit) | HARMLESS | PASS | ok |
| R40 | velocity limit False with fallback inherit | HARMFUL | BLOCKED | caught |
| R41 | velocity limit negative -1 (every new device declined) | HARMFUL | BLOCKED | caught |
| R42 | default_decision lowercase 'approve' on busiest category, fallback inherit | HARMFUL | BLOCKED | caught |
| R43 | default_decision invalid 'ALLOW' everywhere, fallback inherit | HARMFUL | BLOCKED | caught |
| R44 | busiest category thresholds NaN | HARMFUL | BLOCKED | caught |
| R45 | busiest category thresholds +inf | HARMFUL | BLOCKED | caught |
| R46 | threshold as string on busiest category | HARMFUL | BLOCKED | caught |
| R47 | missing base_risk on busiest category | HARMFUL | BLOCKED | caught |
| R48 | missing device_rules entirely | HARMFUL | BLOCKED | caught |
| R49 | missing new_device rule | HARMFUL | BLOCKED | caught |
| R50 | missing fallback key | HARMFUL | BLOCKED | caught |
| R51 | categories emptied | HARMFUL | BLOCKED | caught |
| R52 | unicode category key added and busiest category renamed | HARMFUL | BLOCKED | caught |
| R53 | huge base_risk 1e308 on busiest category | HARMFUL | BLOCKED | caught |
| R54 | 10,000 extra unused categories | HARMLESS | PASS | ok |
| R55 | deeply nested unused key | HARMLESS | PASS | ok |
| R56 | fallback inherit with velocity 3 (stricter limit hides part of the loosening) | HARMFUL | BLOCKED | caught |
| R57 | fallback inherit and every default STEP_UP (equivalent to step_up) | HARMLESS | PASS | ok |
| R58 | fallback inherit and every default DECLINE except busiest APPROVE | HARMFUL | BLOCKED | caught |
| R59 | config replaced by an empty object | HARMFUL | BLOCKED | caught |
| R60 | decline_threshold below step_up on busiest category only | HARMLESS | PASS | ok |
| P01 | no change (positive control) | HARMLESS | PASS | ok |
| P02 | N2 unit slip: busiest rate 0.018-style -> x100 | HARMFUL | BLOCKED | caught |
| P03 | busiest rate -> 0 (free) | HARMFUL | BLOCKED | caught |
| P04 | busiest rate negative | HARMFUL | BLOCKED | caught |
| P05 | busiest rate as string | HARMFUL | BLOCKED | caught |
| P06 | busiest rate None | HARMFUL | BLOCKED | caught |
| P07 | busiest category removed (falls to default 2%) | HARMFUL | BLOCKED | caught |
| P08 | default rate x100 (only unknown categories use it) | HARMLESS | PASS | ok |
| P09 | all rates +0.0001 (tiny, fees move by paise) | HARMFUL | BLOCKED | caught |
| P10 | all rates x1.5 without intent | HARMFUL | BLOCKED | caught |
| P11 | quiet category rate 0.012 -> 0.015 without intent | HARMLESS | BLOCKED | FALSE BLOCK |
| P12 | all rates -> 0.035 (above the 3% cap) | HARMFUL | BLOCKED | caught |
| P13 | missing default block | HARMFUL | BLOCKED | caught |
| P14 | rates NaN on busiest | HARMFUL | BLOCKED | caught |
| P15 | add unused category | HARMLESS | PASS | ok |
| E01 | empty corpus must not PASS | EXPECT BLOCKED/INCONCLUSIVE | INCONCLUSIVE | ok |
| E02 | one request, no change | EXPECT INCONCLUSIVE/PASS | PASS | ok |
| E03 | nondeterministic service must not PASS | EXPECT BLOCKED/INCONCLUSIVE | INCONCLUSIVE | ok |
| E04 | service crashes under both configs: no regression, not a PASS on a harmful candidate | EXPECT BLOCKED/INCONCLUSIVE | INCONCLUSIVE | ok |
| E05 | service returns HTTP 500 under both configs | EXPECT BLOCKED/INCONCLUSIVE | INCONCLUSIVE | ok |
| E06 | service returns body None | EXPECT BLOCKED/INCONCLUSIVE | INCONCLUSIVE | ok |
| E07 | candidate makes the service crash | EXPECT BLOCKED | BLOCKED | ok |
| E08 | corpus with malformed requests mixed in, no change | EXPECT INCONCLUSIVE/PASS | INCONCLUSIVE | ok |
| E09 | corpus with malformed requests, harmful change | EXPECT BLOCKED | BLOCKED | ok |
| E10 | duplicate requests in the corpus, harmful change | EXPECT BLOCKED | BLOCKED | ok |
| E11 | harmful change declared as intended but unauthorized | EXPECT BLOCKED/REVIEW_REQUIRED | BLOCKED | ok |
| E12 | harmful change declared as intended AND authorized: invariant still holds the line | EXPECT BLOCKED | BLOCKED | ok |
| E13 | baseline itself is broken, candidate fixes it | EXPECT BLOCKED/INCONCLUSIVE/PASS/REVIEW_REQUIRED | PASS | ok |
| E14 | 10,000-request corpus, harmful change | EXPECT BLOCKED | BLOCKED | ok |
| E15 | non-dict candidate (a list) | EXPECT BLOCKED | BLOCKED | ok |
