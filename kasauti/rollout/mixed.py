"""Mixed configuration replay (§7.14).

Sequences contain (service, request) steps. Configs are config_override snapshots.
Invariants map names to predicates over the list of response dictionaries.
Handlers must keep state within the replay context, not in mutable globals.
"""
from copy import deepcopy
from itertools import product

from kasauti import io
from kasauti.configaccess import config_override
from kasauti.generate.covering import ipog, measured_coverage
from kasauti.sequences.store import Store, Unsupported


def _run(sequence, assignment, handlers, baseline, candidate, invariants):
    responses, reads = [], []
    try:
        with io.io_context(io.IOContext(Store())):
            for (service, request), version in zip(sequence, assignment, strict=True):
                config = baseline if version == "baseline" else candidate
                with config_override(deepcopy(config)) as step_reads:
                    responses.append(handlers[service](deepcopy(request), None))
                reads.append(step_reads)
    except Unsupported as exc:
        return {"status": "INCONCLUSIVE", "error": str(exc), "responses": responses, "reads": reads}
    except Exception as exc:
        return {"status": "BLOCKED", "failures": ["handler crash"],
                "error": type(exc).__name__, "responses": responses, "reads": reads}
    failures, errors = [], []
    for name, predicate in invariants.items():
        try:
            if not predicate(deepcopy(responses)):
                failures.append(name)
        except Exception as exc:
            errors.append({"invariant": name, "error": type(exc).__name__})
    return {"status": "BLOCKED" if failures else "INCONCLUSIVE" if errors else "PASS",
            "failures": failures, "errors": errors, "responses": responses, "reads": reads}


def verify_mixed(sequences, handlers, baseline, candidate, invariants):
    reasons, evidence = [], []
    uncertain = not invariants
    for index, sequence in enumerate(sequences):
        sequence = list(sequence)
        if not sequence:
            uncertain = True
            continue
        params = {str(i): ("baseline", "candidate") for i in range(len(sequence))}
        controls = [tuple(["baseline"] * len(sequence)), tuple(["candidate"] * len(sequence))]
        assignments = (list(product(("baseline", "candidate"), repeat=len(sequence))) if len(sequence) <= 4
                       else [tuple(row[str(i)] for i in range(len(sequence))) for row in ipog(params)])
        assignments = list(dict.fromkeys(controls + assignments))
        runs = []
        for assignment in assignments:
            result = _run(sequence, assignment, handlers, baseline, candidate, invariants)
            runs.append({"assignment": list(assignment), **result})
        consistent = all(run["status"] == "PASS" for run in runs[:2])
        for run in runs:
            if run["status"] == "INCONCLUSIVE":
                uncertain = True
            if run["status"] == "BLOCKED":
                mixed = len(set(run["assignment"])) > 1
                why = ("unsafe during rollout; each version is consistent alone" if mixed and consistent
                       else "rollout replay violates an invariant or crashes")
                reasons.append({"kind": "mixed_version", "effect": "BLOCKED", "why": why,
                                "sequence": index, "assignment": run["assignment"],
                                "failures": run["failures"]})
        rows = [dict(zip(params, run["assignment"], strict=True)) for run in runs
                if len(run["responses"]) == len(sequence)]
        evidence.append({"sequence": index, "runs": runs, "coverage": measured_coverage(rows, params, 2),
                         "label": "MEASURED", "method": "exhaustive" if len(sequence) <= 4 else "pairwise"})
    verdict = "BLOCKED" if reasons else "INCONCLUSIVE" if uncertain or not evidence else "PASS"
    return {"verdict": verdict, "reasons": reasons, "evidence": evidence}
