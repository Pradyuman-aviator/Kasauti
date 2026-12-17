# @kasauti/web: evidence dashboard

Vite + React + TypeScript. Run everything from the repository root:

```bash
bun run dev      # http://localhost:5173
bun run build    # apps/web/dist, bundled into the public-site Lambda by packages/infra
bun run data     # regenerate public/data/{n1,n2,s6}.json from real engine runs
```

`public/` is copied as is: `data/` holds the scenario records the dashboard reads,
`playground/` the judge playground and `verify/` the in-browser attestation verifier.

Select a gate row with a click, tap, or Enter. N1 and N2 show the recorded
changes and repair options. S6 compares an empty selector with the passing
control. **View JSON** opens the corresponding source file.

**MEASURED** marks counts from the runs. The payment scenarios are
**SIMULATED**. Scenario names, run IDs, request IDs and option numbers
identify records. They are not counts.

`bun run data` writes new run IDs each time, so commit refreshed records on purpose.

Design doc §13.2 · Issue #18 · Owner Aniket (A/B)
