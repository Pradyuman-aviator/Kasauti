"""N13 either-edit interaction in pricing (SIMULATED traffic, §7.11, §14.1).

A 60-edit monthly pricing refresh. For category 5411, `mdr_rate 1.2% -> 1.8%`
and `surcharge 0 -> 1.5%`. Each edit alone keeps `fee <= 3% of amount`
(1.8%, 2.7%); together the fee is 3.3%. Removing either one fixes it, so a
repair that removes both throws away a legitimate edit (over-removal).

The refresh runs under a standing authorization (IA-40) that permits the
quoted fee and rate to change; the fee invariant is never overridable.

Ground truth: the minimum corrective set is computed by brute force over the
60 units (every single-unit removal is re-verified), independent of the
conflict-directed search.
"""

from __future__ import annotations

import copy
import dataclasses
from pathlib import Path
from typing import Any

import yaml

from demo.chillar_pay import data, price_quote
from kasauti.compare.contract import Contract
from kasauti.diff.units import apply_units, diff
from kasauti.repair.search import repair
from kasauti.verify.engine import VerifyInput, verify

CONTRACTS = Path(__file__).parent / "chillar_pay" / "contracts"
INTERACTING = ("categories.5411.mdr_rate", "categories.5411.surcharge")


def refresh_contract() -> Contract:
    """pricing.yaml plus the standing authorization for the monthly refresh."""
    raw = copy.deepcopy(yaml.safe_load((CONTRACTS / "pricing.yaml").read_text(encoding="utf-8")))
    raw["fields"]["$.mdr_rate"] = {"comparator": "numeric", "abs_tol": 0.0, "critical": True}
    raw["permitted_changes"] = [
        {"id": f"monthly-pricing-refresh{suffix}", "authorization": "IA-40", "authorized": True,
         "field": fld, "transitions": [["changed", "changed"]], "max_share": 1.0}
        for suffix, fld in (("", "$.fee"), ("-rate", "$.mdr_rate"))
    ]
    return Contract.from_dict(raw)


def n13_input(n: int = 2000) -> VerifyInput:
    base = data.pricing_n13_baseline()
    return VerifyInput(
        handler=price_quote.handler, profile="pricing", baseline=base,
        candidate=data.pricing_n13_refresh(base), corpus=data.traffic(n),
        contract=refresh_contract(), request_class=data.request_class,
        baseline_version=7, candidate_version=8,
    )


def brute_force_corrective(inp: VerifyInput) -> dict[str, Any]:
    """Minimum corrective set by brute force: is any set of size 0 or 1 enough?"""
    units = diff(inp.baseline, inp.candidate)
    quick = dataclasses.replace(inp, noise_runs=False)
    full_blocks = verify(quick).blocking
    singles = []
    for u in units:
        cfg = apply_units(inp.baseline, [x for x in units if x.id != u.id])
        if not verify(dataclasses.replace(quick, candidate=cfg)).blocking:
            singles.append(u.id)
    size = 0 if not full_blocks else (1 if singles else None)
    return {"units": len(units), "full_candidate_blocked": full_blocks, "min_corrective_size": size,
            "single_unit_repairs": sorted(singles), "verifications": 1 + len(units)}


def run_n13(n: int = 2000) -> dict[str, Any]:
    inp = n13_input(n)
    res = verify(inp)
    print(f"\n== N13 either-edit interaction (pricing, 60-edit refresh; SIMULATED traffic): {res.verdict}")
    for r in res.reasons:
        if r["kind"] == "contract":
            print(f"  [{r['effect']}] contract {r['id']} violated on {r['requests']} of {r['of']} recorded requests")
    rep = repair(inp)
    rep.print()
    truth = brute_force_corrective(inp)
    print(f"\n  ground truth (brute force over {truth['units']} units): minimum corrective set size "
          f"{truth['min_corrective_size']}; single-unit repairs: {', '.join(truth['single_unit_repairs'])}")
    conflict = set(rep.conflicts[0]) if rep.conflicts else set()
    units = diff(inp.baseline, inp.candidate)
    whole = apply_units(inp.baseline, [u for u in units if u.id not in conflict])
    whole_res = verify(dataclasses.replace(inp, candidate=whole, candidate_version="8-whole-set-removed"))
    over = len(conflict) - (truth["min_corrective_size"] or 0)
    print(f"  C1 (v0.3, remove the whole failure-inducing set): reverts {len(conflict)}, keeps "
          f"{len(units) - len(conflict)} of {len(units)} -> {whole_res.verdict}; over-removal {over} edit(s)")
    return {
        "verify": res.record, "repair": rep.to_json(), "ground_truth": truth,
        "c1_whole_set": {"reverted": sorted(conflict), "kept": len(units) - len(conflict),
                         "verdict": whole_res.verdict, "over_removal": over},
        "label": "SIMULATED traffic; MEASURED verdicts",
    }
