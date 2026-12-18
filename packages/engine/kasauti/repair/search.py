"""Corrective repair (§7.11): conflicts by ddmin, minimum-weight hitting sets, re-verify.

Two different questions:
  - Which edits *cause* the failure? ddmin finds a 1-minimal failure-inducing
    set: the explanation, called a conflict.
  - Which edits must be *removed* to fix it? A hitting set of all conflicts.
    If a failure needs edits A and B together, removing either fixes it.

Guarantee wording is fixed: "minimum among repairs consistent with the
failures found". It is the true minimum only if failures are monotone, which
Kasauti does not test.
"""

from __future__ import annotations

import dataclasses
import time
from dataclasses import dataclass, field
from typing import Any

from kasauti.diff.units import Unit, apply_units, diff
from kasauti.repair.ddmin import Budget, ddmin
from kasauti.repair.hitting_set import minimum_hitting_set
from kasauti.verify.engine import VerifyInput, verify

GUARANTEE = "minimum among repairs consistent with the failures found"


@dataclass
class RepairOption:
    option: int
    revert: list[str]
    kept: int
    of: int
    weight: float
    exact: bool
    verdict: str
    reasons: list[dict[str, Any]]
    config: dict[str, Any] = field(repr=False)


@dataclass
class RepairReport:
    conflicts: list[list[str]]
    options: list[RepairOption]
    tests_run: int
    seconds: float
    note: str = ""

    def to_json(self) -> dict[str, Any]:
        return {
            "conflicts": self.conflicts,
            "options": [{k: v for k, v in dataclasses.asdict(o).items() if k != "config"} for o in self.options],
            "guarantee": GUARANTEE,
            "tests_run": self.tests_run,
            "seconds": round(self.seconds, 2),
            "note": self.note,
        }

    def print(self) -> None:
        print(f"\n== Corrective repair ({self.tests_run} replay tests, {self.seconds:.1f} s)")
        for c in self.conflicts:
            print(f"  cause: {len(c)} interacting edit(s): {', '.join(c)}; reverting any one clears it")
        for o in self.options:
            print(f"  repair {o.option}: revert {', '.join(o.revert)} -> kept {o.kept} of {o.of}, re-verified: {o.verdict}")
            for r in o.reasons:
                if r.get("effect") != "PASS":
                    print(f"      [{r['effect']}] {r.get('why') or r.get('id')}")
        print(f"  guarantee: {GUARANTEE}")
        if self.note:
            print(f"  note: {self.note}")


def unit_weights(units: list[Unit], inp: VerifyInput) -> dict[str, float]:
    w = {u.id: 1.0 for u in units}
    for intent in (inp.change_request or {}).get("intents", []):
        if intent.get("authorized") and intent.get("path") in w:
            w[intent["path"]] = 10.0                 # keep authorized intended edits
    for path, weight in (inp.contract.raw.get("repair_weights") or {}).items():
        if path in w:
            w[path] = float(weight)
    return w


def repair(inp: VerifyInput, max_conflicts: int = 5, max_options: int = 3, ddmin_budget: int = 200) -> RepairReport:
    t0 = time.time()
    units = diff(inp.baseline, inp.candidate)
    by_id = {u.id: u for u in units}
    weights = unit_weights(units, inp)
    tests = 0

    def fails(ids: list[str]) -> bool:
        nonlocal tests
        tests += 1
        cfg = apply_units(inp.baseline, [by_id[i] for i in ids])
        return verify(dataclasses.replace(inp, candidate=cfg, noise_runs=False)).blocking

    all_ids = [u.id for u in units]
    conflicts: list[frozenset[str]] = []
    options: list[RepairOption] = []
    found: list[frozenset[str]] = []
    note = ""
    try:
        conflicts.append(frozenset(ddmin(all_ids, fails, ddmin_budget)))
        while len(options) < max_options and len(conflicts) <= max_conflicts:
            hs = minimum_hitting_set(conflicts, weights, exclude=found)
            if hs is None:
                break
            kept = [i for i in all_ids if i not in hs.units]
            if fails(kept):                                   # a failure we haven't explained yet
                conflicts.append(frozenset(ddmin(kept, fails, ddmin_budget)))
                continue
            found.append(hs.units)
            cfg = apply_units(inp.baseline, [by_id[i] for i in kept])
            child = verify(dataclasses.replace(inp, candidate=cfg, candidate_version=f"{inp.candidate_version}-repair"))
            options.append(RepairOption(len(options) + 1, sorted(hs.units), len(kept), len(all_ids), hs.weight,
                                        hs.exact, child.verdict, child.reasons, cfg))
    except Budget as exc:
        note = f"search budget exhausted: {exc}"
    if options and all(o.verdict != "PASS" for o in options):
        # Every minimal repair still needs a human. Also offer reverting all of them together:
        # it keeps fewer edits but may pass without one.
        union = sorted(set().union(*(o.revert for o in options)))
        if len(union) > max(len(o.revert) for o in options):
            kept = [i for i in all_ids if i not in union]
            cfg = apply_units(inp.baseline, [by_id[i] for i in kept])
            child = verify(dataclasses.replace(inp, candidate=cfg, candidate_version=f"{inp.candidate_version}-repair"))
            if child.verdict == "PASS":
                options.append(RepairOption(len(options) + 1, union, len(kept), len(all_ids),
                                            sum(weights[i] for i in union), False, child.verdict, child.reasons, cfg))
    options.sort(key=lambda o: ({"PASS": 0, "REVIEW_REQUIRED": 1}.get(o.verdict, 2), o.weight))
    for i, o in enumerate(options, 1):
        o.option = i
    return RepairReport([sorted(c) for c in conflicts], options, tests, time.time() - t0, note)
