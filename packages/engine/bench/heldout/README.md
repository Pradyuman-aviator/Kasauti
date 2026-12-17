# Held-out benchmark (§14.4, issue #32)

Results on scenarios the rule-writers saw are circular. This folder holds the
cases written **after** the rules were frozen, by people who did not write them.
They are the headline number, misses included.

## Protocol

1. **Freeze, Sat 19 Dec 12:00 IST.** Run `python -m bench.heldout_run freeze` and commit
   `bench/heldout/FREEZE.json`. It holds the SHA-256 of every file that decides a
   verdict: the engine, comparators, diff, contracts and demo services.
2. **Write cases.** At least 6, at least 3 aimed at v0.4 mechanisms, and 2-3 from
   someone outside the team. Copy `cases/_template.yaml`. Write `expected` before
   running anything, and commit the case before running it.
3. **Run.** `python -m bench.heldout_run` writes `docs/heldout.md` and `docs/heldout.json`.
   Misses are listed first. If a frozen file changed, or a case is dated before the
   freeze, the report says so at the top and those results do not count as held-out.
4. **Do not fix rules to pass a case.** A miss stays in the report. A later fix
   gets a new freeze and new cases.

Ground truth is the author's label, not an oracle. Every number is MEASURED on a
local replay of 2,000 requests.
