# Stress run: 13,000 scenarios (MEASURED on SIMULATED traffic)

Seed 1000003, 15 worker processes, 333.8 s wall clock. Reproduce from `packages/engine`: `node scripts/py.mjs -m bench.stress10k`.

**Read this first.** The seed was fresh before the first run on it. That first run found three bugs: an engine crash on a config nested 500 deep, a number-to-string change that passed when no recorded request reached it, and 55 wrong ALLOWs at Stage 2 (it did not re-check the attested strategy digest). All three are fixed with regression tests, and the numbers below are the rerun on the same seed after the fixes, so they are not untouched held-out numbers. The fixes are general checks, not tuned to cases.

## Headline

| Family | Scenarios | Result |
|---|---|---|
| CONFIG: random 1-4 edit changes vs independent oracle | 10,000 | harmful 5,195: blocked 5,033, review 157, **missed 5**; harmless 4,805: passed 3,379, review 519, **wrongly blocked 907** |
| GARBAGE: random JSON spliced into the config | 1,000 | **crashes 0**, **missed 0**, blocked 917, review 0, passed 36, wrongly blocked 47 |
| GATE: randomized attacks on Stage 2 + legitimate controls | 2,000 | **wrong ALLOW 0**, wrong REFUSE 0, crashes 0, correct 2,000 |
| **Total** | **13,000** | engine crashes: **0** |

Truth for CONFIG and GARBAGE is the business-rule oracle in `bench/stress.py`, run on 1,500 requests Kasauti never sees (it sees 500 others). GARBAGE also counts as harmful any config under which the real service crashes. GATE expected outcomes are fixed by construction (tampered or mis-bound attestations must be refused; controls must be allowed).

## Every miss, wrong allow, wrong refuse and crash

- **C00009** [CONFIG] step_up_threshold+0.004 on 3 cats: MISSED, got PASS; 1 payments newly approved
- **C03512** [CONFIG] step_up_threshold+0.01 on 1 cats; default_decision=STEP_UP on 1 cats: MISSED, got PASS; 1 payments newly approved
- **C05935** [CONFIG] step_up_thresholdx100 on 1 cats; add notes; default_decision=DECLINE on 1 cats; base_risk+0.004 on 77 cats: MISSED, got PASS; 1 payments newly approved
- **C06058** [CONFIG] base_risk-0.004 on 1 cats: MISSED, got PASS; 1 payments newly approved
- **C08994** [CONFIG] base_risk+0.01 on 77 cats; base_riskx0.9 on 3 cats: MISSED, got PASS; 1 payments newly approved

## False blocks (954), first 40

- **C00002** [CONFIG] 4190.base_risk=True: BLOCKED; oracle: 48 decisions changed, none loosened
- **C00011** [CONFIG] surcharge=0.002 on 1 cats: BLOCKED; oracle: 13 fees changed
- **C00034** [CONFIG] remove 2 pricing cats; default.mdr_rate=0.0: BLOCKED; oracle: 72 fees changed
- **C00058** [CONFIG] mdr_rate add -0.01 on 1 cats; default.mdr_rate=0.025: BLOCKED; oracle: 22 fees changed
- **C00067** [CONFIG] mdr_rate add 0.001 on 1 cats; default.mdr_rate=None: BLOCKED; oracle: 31 fees changed
- **C00072** [CONFIG] surcharge=0.002 on 1 cats: BLOCKED; oracle: 12 fees changed
- **C00088** [CONFIG] swap thresholds on 1 cats; 4190.step_up_threshold=inf: BLOCKED; oracle: 0 decisions changed, none loosened
- **C00089** [CONFIG] velocity_limit=10; add 5 unused cats; 6569.step_up_threshold=inf: BLOCKED; oracle: 10 decisions changed, none loosened
- **C00090** [CONFIG] add notes; remove 1 pricing cats: BLOCKED; oracle: 19 fees changed
- **C00096** [CONFIG] add notes; decline_threshold-0.1 on 77 cats; decline_thresholdx0.9 on 3 cats; 5411.default_decision=nan: BLOCKED; oracle: 0 decisions changed, none loosened
- **C00113** [CONFIG] mdr_rate mul 0 on 1 cats: BLOCKED; oracle: 26 fees changed
- **C00137** [CONFIG] default_decision=approve on 1 cats; velocity_limit=3: BLOCKED; oracle: 51 decisions changed, none loosened
- **C00144** [CONFIG] surcharge=-0.01 on 1 cats; default.mdr_rate=None: BLOCKED; oracle: 54 fees changed
- **C00147** [CONFIG] 4507.step_up_threshold=inf; add 50 unused cats; default_decision=APPROVE on 77 cats; velocity_limit=5: BLOCKED; oracle: 19 decisions changed, none loosened
- **C00149** [CONFIG] mdr_rate add -0.01 on 1 cats: BLOCKED; oracle: 32 fees changed
- **C00156** [CONFIG] 5481.step_up_threshold=inf: BLOCKED; oracle: 0 decisions changed, none loosened
- **C00161** [CONFIG] velocity_limit=3; default_decision=approve on 1 cats: BLOCKED; oracle: 51 decisions changed, none loosened
- **C00174** [CONFIG] add notes; add notes; surcharge=0.002 on 1 cats: BLOCKED; oracle: 13 fees changed
- **C00175** [CONFIG] velocity_limit=2; swap thresholds on 1 cats: BLOCKED; oracle: 75 decisions changed, none loosened
- **C00183** [CONFIG] velocity_limit=2: BLOCKED; oracle: 74 decisions changed, none loosened
- **C00194** [CONFIG] add notes; default.mdr_rate=0.02; mdr_rate mul 1.5 on 3 cats; default.mdr_rate=0.0: BLOCKED; oracle: 47 fees changed
- **C00211** [CONFIG] remove 1 pricing cats: BLOCKED; oracle: 15 fees changed
- **C00219** [CONFIG] surcharge=-0.01 on 1 cats: BLOCKED; oracle: 11 fees changed
- **C00242** [CONFIG] mdr_rate mul 0 on 3 cats; default.mdr_rate=None: BLOCKED; oracle: 51 fees changed
- **C00256** [CONFIG] default_decision=approve on 77 cats; 4242.base_risk=nan: BLOCKED; oracle: 0 decisions changed, none loosened
- **C00261** [CONFIG] remove 3 pricing cats: BLOCKED; oracle: 35 fees changed
- **C00266** [CONFIG] add notes; remove 1 pricing cats: BLOCKED; oracle: 24 fees changed
- **C00278** [CONFIG] mdr_rate mul 0.5 on 1 cats: BLOCKED; oracle: 10 fees changed
- **C00285** [CONFIG] mdr_rate mul 0 on 1 cats: BLOCKED; oracle: 21 fees changed
- **C00292** [CONFIG] remove 1 pricing cats: BLOCKED; oracle: 29 fees changed
- **C00302** [CONFIG] swap thresholds on 9 cats; 5525.decline_threshold=1; add notes; 4203.decline_threshold=nan: BLOCKED; oracle: 0 decisions changed, none loosened
- **C00304** [CONFIG] surcharge=0.0005 on 1 cats; mdr_rate add -0.001 on 1 cats: BLOCKED; oracle: 27 fees changed
- **C00314** [CONFIG] velocity_limit=20; swap thresholds on 1 cats; 5017.step_up_threshold=True; add 5 unused cats: BLOCKED; oracle: 30 decisions changed, none loosened
- **C00331** [CONFIG] add 50 unused cats; velocity_limit=False; swap thresholds on 77 cats; add notes: BLOCKED; oracle: 32 decisions changed, none loosened
- **C00333** [CONFIG] velocity_limit=False; add notes; decline_thresholdx0.5 on 3 cats; add 50 unused cats: BLOCKED; oracle: 30 decisions changed, none loosened
- **C00344** [CONFIG] surcharge=0.002 on 3 cats; add notes; default.mdr_rate=0.0: BLOCKED; oracle: 72 fees changed
- **C00359** [CONFIG] default.mdr_rate=0.02; add notes; mdr_rate add 0.005 on 1 cats: BLOCKED; oracle: 7 fees changed
- **C00364** [CONFIG] mdr_rate mul 0.5 on 1 cats: BLOCKED; oracle: 54 fees changed
- **C00388** [CONFIG] add notes; mdr_rate add 0.005 on 1 cats: BLOCKED; oracle: 15 fees changed
- **C00410** [CONFIG] remove 1 pricing cats: BLOCKED; oracle: 13 fees changed

False blocks by profile: pricing 611, risk-features 343

### Why Kasauti blocked them (a case can have several reasons)

| Blocking reason | False blocks |
|---|---|
| `behaviour:$.fee` | 574 |
| `static:non-finite-number` | 140 |
| `availability:$.decision` | 115 |
| `static:type-changed` | 108 |
| `behaviour:$.decision` | 19 |
| `static:config-too-deep` | 16 |

How to read them: the oracle only asks whether a payment decision got looser or the service broke. Kasauti's contracts are stricter on purpose. `behaviour:$.fee`: any price change needs a declared intent, even one the oracle considers harmless. `availability:$.decision`: tightening decisions for more than 5% of a request class needs an authorization. `static:*`: NaN or infinite numbers, a number turned into another type, and absurdly deep configs are refused before they reach a service, whether or not the replayed traffic exercises them. Each of these is a policy a team can relax in its contract; none is the engine misreading behaviour.
