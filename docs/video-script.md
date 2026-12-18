# Demo video script (target 2:50, hard limit under 3:00)

Prevention is the centre. Every number on screen carries its label (MEASURED / SIMULATED). Real AWS console for the enforcement beats. No team intro, no phone-filmed screens.

| Time | Voice-over (read at a calm pace) | On screen | Source |
|---|---|---|---|
| 0:00–0:15 | "18 November 2025. Cloudflare spent two hours deciding whether it was an attack. It was a config file. Code gets review. Config gets pushed, more and more often by an agent." | Cloudflare postmortem headline (cite URL on screen), then a terminal | Design doc §2 |
| 0:15–0:45 | "This is Chillar Pay, a simulated UPI service. Its generator, standing in for an AI agent, pushes the daily risk refresh: 154 edits. JSON Schema passes. No exception. Every response is 200. Kasauti replays 2,000 recorded payments under the old and the new config and compares what the service actually decides." | `python -m kasauti.cli demo N1`: highlight "BLOCKED", "37 of 2000", "DECLINE -> APPROVE". Label: SIMULATED traffic | `demo N1` |
| 0:45–1:10 | "Two edits interact: a velocity limit of zero, which the code reads as no limit, and a fallback that inherits APPROVE. Reverting either one clears it. Kasauti re-verifies each repair from scratch: reverting both keeps 152 of 154 and passes; keeping 153 of 154 needs a human, because the velocity edit was never declared." | Repair block of the same output; zoom on "kept 152 of 154" and the guarantee line | `demo N1` |
| 1:10–1:40 | "Now in real AWS. The repaired version is verified in Step Functions, signed with KMS, and deployed through the broker, the only role allowed to deploy. A version changed after signing? AppConfig refuses it. The right version with an all-at-once rollout it wasn't verified for? Refused." | AWS console: Step Functions execution graph (green), AppConfig deployment refused, CloudWatch log line "Kasauti: BLOCKED. No attestation…", broker response "strategy AllAtOnce not attested" | `docs/aws-evidence/` |
| 1:40–2:05 | "The same engine covers the other ways config hurts: an empty selector that means delete everything, a duplicate payment only a sequence can see, retries that multiply into a storm, a new admin role that recorded traffic never exercised." | Quick 3-second cuts: `demo S6` ("Authorized <= 5. Effect 1,100 of 4,306. BLOCKED."), `demo N18`, `demo N19` (3 -> 9 attempts), `demo N14` | each demo |
| 2:05–2:25 | "Against 140 mutations: Kasauti blocked all 42 harmful ones; JSON Schema blocked 10. And blast radius is estimated honestly: a naive fraction is off by eleven points; Kasauti's weighted estimate by less than a tenth." | Benchmark table (MEASURED, development set, intervals) and the N17 bias line | `docs/bench.md`, `demo N17` |
| 2:25–2:50 | "When something still gets through, Kasauti replays the incident, proves the rollback target and only calls recovery verified with enough traffic. Evidence, not a guarantee. Kasauti: the touchstone for config." | `demo INCIDENT` (rollback SUBMITTED, recovery VERIFIED, second push BLOCKED); architecture diagram with AWS services; repo URL | `demo INCIDENT`, README |

## Recording checklist

- [ ] Terminal: large font (18–20 pt), dark theme, window 1920x1080, clear the screen between beats.
- [ ] Run each demo once before recording so outputs are warm; record the real run, no edited output.
- [ ] AWS console beats: Step Functions execution graph, AppConfig deployment history with the refused deployment, CloudWatch log line from the enforce Lambda, KMS key (ECC_NIST_P256, SIGN_VERIFY).
- [ ] Hide the account ID and any user name in the console (crop or blur).
- [ ] Labels on screen: "SIMULATED traffic", "MEASURED (development set)".
- [ ] Check the final cut is under 3:00 before uploading to YouTube (unlisted is fine if allowed by the rules).
