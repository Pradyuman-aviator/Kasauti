# Kasauti documentation

- [claims.md](claims.md): every claim with its label (MEASURED / ESTIMATED / SIMULATED) and evidence
- [bench.md](bench.md) / bench.json: benchmark on the development set
- heldout.md / heldout.json: held-out results, written by `python -m bench.heldout_run` after the rules freeze
- [aws-evidence/](aws-evidence/): runs against real AWS (account ID masked)
- [validation/](validation/): sandbox isolation evidence
- [Kasauti pitch (2:58)](video/kasauti-final.mp4)

See the [engineering guide](engineering.md) for architecture, deployment and [implementation status](engineering.md#status).
