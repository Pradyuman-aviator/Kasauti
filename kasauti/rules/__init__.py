"""Rules: static checks, mining, tiers T0-T3, lifecycle, weakening checks.

- static.py, risk_features.py, bot_features.py: static T0/T1 checks before replay (#10)
- structure.py: conservative structural mining (T1 drift findings)
- lifecycle.py: tiers, lifecycle states, promotion criteria, revalidation (#22);
  transitions go through kasauti.policyapi.api.PolicyStore (no silent weakening)
- draftcheck.py: replay check for drafted invariants (holds on known-good, scored on known-bad)
- drafter.py: drafts invariants with Claude on Bedrock; drafts are PROPOSED T3 and never
  enforced directly (lifecycle.eligibility); a person adds them to the contract

Not yet: the policy compiler's rule-conflict checks (§7.7).
Design doc: §7.7. Issues: #10, #22.
"""
