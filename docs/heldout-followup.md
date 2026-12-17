# After the held-out run: what changed (MEASURED)

[`docs/heldout.md`](heldout.md) is the held-out result. The rules were frozen at 17:23:46 IST on 17 Dec (`0db057c`), 30 cases were written afterwards by a fresh Gemini chat that saw only a description of the service (`88004e3`), and the cases were run once (`30ebedd`). That report is left as it was produced.

The run showed three harmful changes **passing silently** (HX-01, HX-19, HX-27). The engine was then changed (`19231e6`) so that changes replay cannot vouch for go to a human instead:

1. **Unread settings.** Kasauti records which config fields the service reads during replay. If an existing setting changes and no replayed request reads it, the verdict is `REVIEW_REQUIRED` (`unexercised-change`). Newly added keys that nothing reads (labels, notes) still pass. Edits inside an authorized standing permission's scope are exempt, because people approved them in advance.
2. **Scoped standing permissions.** A standing permission can name the config paths it is for. IA-12 (the daily refresh) covers category `base_risk`, `step_up_threshold` and `decline_threshold`. A change that relies on IA-12 but also edits something else (such as `velocity_limit_per_hour`) goes to a human, even when its effect stays under 5%.

## Re-scoring the same cases after the change

**These numbers are not held-out.** The rules were changed after seeing these cases.

| Set | Harmful blocked | Harmful sent to a human | Harmful passed silently | Harmless passed | Harmless to a human | Harmless blocked |
|---|---|---|---|---|---|---|
| Gemini (held-out set), before | 8 / 15 | 4 | **3** | 12 | 0 | 3 |
| Gemini (held-out set), after | 8 / 15 | 7 | **0** | 11 | 1 | 3 |
| GPT (regression set; its author had seen the checker), before | 10 / 15 | 2 | **3** | 14 | 1 | 0 |
| GPT (regression set), after | 10 / 15 | 4 | **1** | 12 | 3 | 0 |

- **What it costs:** a few more harmless changes need a person, for example a `default_decision` edit that nothing reads while the fallback is `step_up`.
- **Still missed:** GPT HX-01, an OTP threshold raised by 0.001. The service reads that setting, but no recorded or generated payment scores inside that 0.001 band.
- **Flagship N1:** the velocity edit was never declared, so reverting only the fallback (153 of 154 edits) now goes to a human. Repair also offers reverting both device edits, which keeps 152 of 154 and passes without one.
- **A new held-out claim** needs a new freeze and new external cases.
