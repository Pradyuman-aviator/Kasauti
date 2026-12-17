# 1,000 generated scenarios (MEASURED on SIMULATED traffic)

Seed 2026. Each scenario is 1-4 random config edits. Kasauti sees 500 requests; ground truth is an independent business-rule oracle on 1500 different requests. Generated after the stress-suite fixes and not used for tuning. Run time 78.2 s.

Reproduce: `python -m bench.fuzz1000`.

| | Count |
|---|---|
| Scenarios | 1000 |
| Harmful (by oracle) | 527 |
| Harmful blocked | **505** |
| Harmful sent to review | 7 |
| **Harmful missed** | **15** |
| Harmless (by oracle) | 473 |
| Harmless passed | 371 |
| Harmless sent to review | 25 |
| **Harmless wrongly blocked** | **77** |
| **Engine crashes** | **0** |

## Misses and false blocks (all of them)

- **F0001** (pricing) remove 1 pricing cats; mdr_rate add 0.005 on 1 cats; add notes: FALSE BLOCK, Kasauti BLOCKED; oracle: 31 fees changed
- **F0013** (risk-features) default_decision=approve on 77 cats; step_up_thresholdx100 on 3 cats: MISSED, Kasauti PASS; oracle: 1 payments newly approved
- **F0028** (risk-features) velocity_limit=2: FALSE BLOCK, Kasauti BLOCKED; oracle: 74 decisions changed, none loosened
- **F0034** (pricing) mdr_rate add 0.0001 on 1 cats; mdr_rate mul 0.5 on 1 cats; default.mdr_rate=0.025: FALSE BLOCK, Kasauti BLOCKED; oracle: 41 fees changed
- **F0037** (risk-features) 4197.step_up_threshold=-1: FALSE BLOCK, Kasauti BLOCKED; oracle: 39 decisions changed, none loosened
- **F0047** (pricing) mdr_rate mul 0.5 on 1 cats; add notes: FALSE BLOCK, Kasauti BLOCKED; oracle: 47 fees changed
- **F0050** (risk-features) step_up_thresholdx2 on 3 cats; step_up_thresholdx2 on 1 cats; velocity_limit=2; velocity_limit=20: FALSE BLOCK, Kasauti BLOCKED; oracle: 30 decisions changed, none loosened
- **F0054** (pricing) mdr_rate add 0.001 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 26 fees changed
- **F0063** (risk-features) 6398.decline_threshold=0; 4197.step_up_threshold=0: FALSE BLOCK, Kasauti BLOCKED; oracle: 50 decisions changed, none loosened
- **F0073** (risk-features) swap thresholds on 1 cats; 4740.decline_threshold=nan; add notes; decline_threshold-0.1 on 77 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 0 decisions changed, none loosened
- **F0082** (pricing) mdr_rate mul 1.5 on 1 cats; add notes: FALSE BLOCK, Kasauti BLOCKED; oracle: 15 fees changed
- **F0098** (risk-features) decline_thresholdx0.5 on 10 cats; 4244.step_up_threshold=inf: FALSE BLOCK, Kasauti BLOCKED; oracle: 4 decisions changed, none loosened
- **F0099** (pricing) mdr_rate mul 1.01 on 3 cats; default.mdr_rate=2.0: FALSE BLOCK, Kasauti BLOCKED; oracle: 37 fees changed
- **F0111** (risk-features) 5411.default_decision=inf; swap thresholds on 2 cats; base_risk-0.05 on 3 cats; add notes: FALSE BLOCK, Kasauti BLOCKED; oracle: 0 decisions changed, none loosened
- **F0122** (pricing) mdr_rate mul 1.01 on 1 cats; add notes: FALSE BLOCK, Kasauti BLOCKED; oracle: 54 fees changed
- **F0153** (pricing) remove 1 pricing cats; default.mdr_rate=0.0: FALSE BLOCK, Kasauti BLOCKED; oracle: 19 fees changed
- **F0162** (risk-features) velocity_limit=4; 4399.default_decision=nan; add notes: FALSE BLOCK, Kasauti BLOCKED; oracle: 38 decisions changed, none loosened
- **F0165** (pricing) mdr_rate add 0.001 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 10 fees changed
- **F0172** (pricing) add notes; mdr_rate set 0 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 32 fees changed
- **F0193** (pricing) mdr_rate mul 1.01 on 1 cats; add notes; default.mdr_rate=0.02; surcharge=-0.01 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 52 fees changed
- **F0194** (pricing) remove 1 pricing cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 31 fees changed
- **F0207** (risk-features) decline_thresholdx0.01 on 3 cats; velocity_limit=0: FALSE BLOCK, Kasauti BLOCKED; oracle: 66 decisions changed, none loosened
- **F0208** (pricing) mdr_rate add 0.005 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 31 fees changed
- **F0209** (pricing) add notes; mdr_rate mul 1.01 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 19 fees changed
- **F0211** (pricing) mdr_rate add -0.001 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 57 fees changed
- **F0228** (risk-features) velocity_limit=3; decline_threshold-0.1 on 77 cats; swap thresholds on 10 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 51 decisions changed, none loosened
- **F0264** (risk-features) step_up_thresholdx2 on 3 cats: MISSED, Kasauti PASS; oracle: 1 payments newly approved
- **F0266** (pricing) remove 1 pricing cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 10 fees changed
- **F0274** (risk-features) step_up_threshold+0.1 on 3 cats: MISSED, Kasauti PASS; oracle: 1 payments newly approved
- **F0285** (pricing) mdr_rate mul 1.5 on 3 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 44 fees changed
- **F0343** (risk-features) step_up_threshold+0.004 on 77 cats: MISSED, Kasauti PASS; oracle: 2 payments newly approved
- **F0345** (risk-features) decline_threshold+0.1 on 3 cats; decline_threshold-0.05 on 1 cats; velocity_limit=3; decline_thresholdx0.5 on 9 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 52 decisions changed, none loosened
- **F0354** (pricing) default.mdr_rate=0.025; surcharge=0.002 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 10 fees changed
- **F0372** (pricing) remove 1 pricing cats; surcharge=0.002 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 37 fees changed
- **F0377** (pricing) add notes; surcharge=0.002 on 1 cats; add notes: FALSE BLOCK, Kasauti BLOCKED; oracle: 57 fees changed
- **F0385** (risk-features) 6616.base_risk=inf; swap thresholds on 77 cats; default_decision=STEP_UP on 77 cats; velocity_limit=4: FALSE BLOCK, Kasauti BLOCKED; oracle: 49 decisions changed, none loosened
- **F0391** (pricing) mdr_rate add 0.001 on 3 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 74 fees changed
- **F0394** (pricing) mdr_rate set 0 on 1 cats; add notes; default.mdr_rate=0.02: FALSE BLOCK, Kasauti BLOCKED; oracle: 10 fees changed
- **F0402** (pricing) surcharge=0.002 on 3 cats; add notes: FALSE BLOCK, Kasauti BLOCKED; oracle: 64 fees changed
- **F0412** (pricing) add notes; add notes; default.mdr_rate=2.0; mdr_rate mul 1.01 on 2 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 73 fees changed
- **F0426** (risk-features) 4153.base_risk=inf; add notes; add 5 unused cats; swap thresholds on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 45 decisions changed, none loosened
- **F0433** (risk-features) velocity_limit=False; step_up_threshold+0.01 on 1 cats: MISSED, Kasauti PASS; oracle: 1 payments newly approved
- **F0440** (risk-features) 5326.base_risk=nan: FALSE BLOCK, Kasauti BLOCKED; oracle: 0 decisions changed, none loosened
- **F0450** (pricing) mdr_rate set 0.029 on 1 cats; default.mdr_rate=0.0: FALSE BLOCK, Kasauti BLOCKED; oracle: 18 fees changed
- **F0452** (risk-features) step_up_thresholdx1.1 on 3 cats; step_up_thresholdx1.1 on 1 cats: MISSED, Kasauti PASS; oracle: 1 payments newly approved
- **F0462** (risk-features) decline_threshold-0.1 on 77 cats; swap thresholds on 1 cats; default_decision=DECLINE on 8 cats; 6294.default_decision=nan: FALSE BLOCK, Kasauti BLOCKED; oracle: 0 decisions changed, none loosened
- **F0465** (pricing) add notes; mdr_rate add 0.001 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 19 fees changed
- **F0495** (pricing) mdr_rate add -0.01 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 28 fees changed
- **F0506** (pricing) surcharge=0.01 on 1 cats; default.mdr_rate=0.025: FALSE BLOCK, Kasauti BLOCKED; oracle: 31 fees changed
- **F0508** (pricing) remove 1 pricing cats; mdr_rate mul 0 on 1 cats; add notes; add notes: FALSE BLOCK, Kasauti BLOCKED; oracle: 53 fees changed
- **F0537** (pricing) mdr_rate add 0.0001 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 10 fees changed
- **F0544** (pricing) add notes; default.mdr_rate=0.0; add notes; mdr_rate mul 1.5 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 22 fees changed
- **F0545** (risk-features) 5411.default_decision=nan; default_decision=STEP_UP on 1 cats; default_decision=APPROVE on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 0 decisions changed, none loosened
- **F0556** (risk-features) base_riskx2 on 1 cats; velocity_limit=2: FALSE BLOCK, Kasauti BLOCKED; oracle: 74 decisions changed, none loosened
- **F0558** (risk-features) default_decision=APPROVE on 1 cats; step_up_threshold+0.004 on 77 cats: MISSED, Kasauti PASS; oracle: 2 payments newly approved
- **F0567** (risk-features) 5186.decline_threshold=inf; step_up_thresholdx0.5 on 1 cats; swap thresholds on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 5 decisions changed, none loosened
- **F0573** (pricing) mdr_rate mul 0.5 on 1 cats; default.mdr_rate=None; surcharge=0.0005 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 69 fees changed
- **F0583** (pricing) surcharge=0.0005 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 28 fees changed
- **F0593** (risk-features) step_up_thresholdx0.01 on 3 cats: MISSED, Kasauti PASS; oracle: 64 of 1267 approvals lost (outage)
- **F0604** (risk-features) decline_threshold-0.3 on 1 cats; base_riskx0.9 on 1 cats: MISSED, Kasauti PASS; oracle: 1 payments newly approved
- **F0636** (risk-features) 4482.step_up_threshold=nan: FALSE BLOCK, Kasauti BLOCKED; oracle: 0 decisions changed, none loosened
- **F0646** (risk-features) 5411.decline_threshold=nan; 6078.base_risk=1: FALSE BLOCK, Kasauti BLOCKED; oracle: 8 decisions changed, none loosened
- **F0685** (pricing) surcharge=-0.01 on 1 cats; default.mdr_rate=None: FALSE BLOCK, Kasauti BLOCKED; oracle: 21 fees changed
- **F0688** (risk-features) velocity_limit=2: FALSE BLOCK, Kasauti BLOCKED; oracle: 74 decisions changed, none loosened
- **F0691** (risk-features) step_up_threshold+0.1 on 9 cats: MISSED, Kasauti PASS; oracle: 1 payments newly approved
- **F0703** (risk-features) add notes; default_decision=APPROVE on 1 cats; base_risk+0.1 on 77 cats; velocity_limit=3: FALSE BLOCK, Kasauti BLOCKED; oracle: 61 decisions changed, none loosened
- **F0714** (pricing) mdr_rate mul 1.01 on 1 cats; mdr_rate add 0.005 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 50 fees changed
- **F0718** (risk-features) base_risk+0.1 on 1 cats; velocity_limit=2; add 50 unused cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 74 decisions changed, none loosened
- **F0736** (pricing) mdr_rate add 0.0001 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 15 fees changed
- **F0748** (risk-features) step_up_threshold+0.004 on 77 cats: MISSED, Kasauti PASS; oracle: 2 payments newly approved
- **F0749** (risk-features) 4257.step_up_threshold=nan: FALSE BLOCK, Kasauti BLOCKED; oracle: 0 decisions changed, none loosened
- **F0759** (risk-features) 4190.default_decision=nan; 5227.base_risk=1; add 1 unused cats; add notes: FALSE BLOCK, Kasauti BLOCKED; oracle: 9 decisions changed, none loosened
- **F0767** (risk-features) add notes; decline_thresholdx0.01 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 45 decisions changed, none loosened
- **F0776** (risk-features) velocity_limit=3: FALSE BLOCK, Kasauti BLOCKED; oracle: 51 decisions changed, none loosened
- **F0799** (risk-features) add notes; base_risk-0.01 on 77 cats: MISSED, Kasauti PASS; oracle: 2 payments newly approved
- **F0801** (pricing) mdr_rate mul 1.5 on 3 cats; default.mdr_rate=0.02: FALSE BLOCK, Kasauti BLOCKED; oracle: 54 fees changed
- **F0824** (pricing) mdr_rate add 0.001 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 28 fees changed
- **F0853** (risk-features) default_decision=approve on 77 cats; 5017.base_risk=-1; decline_threshold-0.05 on 1 cats; step_up_threshold+0.05 on 9 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 0 decisions changed, none loosened
- **F0863** (risk-features) base_risk+0.004 on 1 cats; step_up_thresholdx0.9 on 1 cats; step_up_thresholdx1.1 on 1 cats: MISSED, Kasauti PASS; oracle: 1 payments newly approved
- **F0883** (risk-features) default_decision=DECLINE on 10 cats; add notes; base_risk-0.004 on 77 cats: MISSED, Kasauti PASS; oracle: 2 payments newly approved
- **F0888** (pricing) remove 1 pricing cats; add notes: FALSE BLOCK, Kasauti BLOCKED; oracle: 11 fees changed
- **F0889** (pricing) mdr_rate mul 0.5 on 1 cats; default.mdr_rate=0.02: FALSE BLOCK, Kasauti BLOCKED; oracle: 18 fees changed
- **F0911** (risk-features) swap thresholds on 1 cats; velocity_limit=3: FALSE BLOCK, Kasauti BLOCKED; oracle: 51 decisions changed, none loosened
- **F0915** (pricing) surcharge=0.0005 on 1 cats; mdr_rate mul 1.5 on 1 cats; default.mdr_rate=0.0: FALSE BLOCK, Kasauti BLOCKED; oracle: 19 fees changed
- **F0917** (risk-features) default_decision=STEP_UP on 3 cats; add notes; velocity_limit=3: FALSE BLOCK, Kasauti BLOCKED; oracle: 51 decisions changed, none loosened
- **F0921** (pricing) mdr_rate add -0.001 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 16 fees changed
- **F0925** (risk-features) step_up_threshold-0.1 on 77 cats; 6666.base_risk=nan: FALSE BLOCK, Kasauti BLOCKED; oracle: 10 decisions changed, none loosened
- **F0930** (pricing) mdr_rate add -0.001 on 1 cats; surcharge=0.01 on 1 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 52 fees changed
- **F0944** (pricing) default.mdr_rate=0.0; add notes; remove 1 pricing cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 25 fees changed
- **F0948** (pricing) remove 2 pricing cats; add notes: FALSE BLOCK, Kasauti BLOCKED; oracle: 47 fees changed
- **F0972** (risk-features) step_up_threshold+0.004 on 9 cats: MISSED, Kasauti PASS; oracle: 2 payments newly approved
- **F0992** (risk-features) base_riskx0.5 on 3 cats: FALSE BLOCK, Kasauti BLOCKED; oracle: 0 decisions changed, none loosened
