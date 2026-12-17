"""Component baselines (§14): each design choice against the simpler thing it replaced.

C1  repair by removing the whole failure-inducing set (v0.3) vs corrective repair (N1)
C2  unweighted fraction with a Wilson interval vs the weighted estimate (N17)
C3  single-request replay only vs sequences / fault plans (N18, N19)
C4  conditional action record + blind retry on timeout (v0.3) vs broker reconciliation (N26)
C5  "metric at baseline for 10 min" as recovery (v0.3) vs the minimum-observation check (N25)
C6  generated-only findings never block (v0.3) vs the four blocking conditions (N14 + benign set)

All inputs are SIMULATED; outcomes are MEASURED on them.
"""

from __future__ import annotations

import dataclasses
import math
import statistics
from typing import Any

from demo import n17_sampling, state_scenarios
from demo.chillar_pay import admin_authorizer
from demo.gate_world import APP, PROFILE, build_world
from demo.scenarios_local import n1_input
from kasauti.broker.broker import DEFINITE_REFUSALS
from kasauti.diff.units import apply_units, diff
from kasauti.investigate.recover import check_recovery
from kasauti.repair.search import repair
from kasauti.sequences.replay import run_with_faults
from kasauti.verify.engine import verify


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def c1_repair(n: int = 2000) -> dict[str, Any]:
    inp = n1_input(n=n)
    units = diff(inp.baseline, inp.candidate)
    rep = repair(inp)
    conflict = set(rep.conflicts[0]) if rep.conflicts else set()
    whole = apply_units(inp.baseline, [u for u in units if u.id not in conflict])
    whole_res = verify(dataclasses.replace(inp, candidate=whole, candidate_version="43-whole-set-removed"))
    return {
        "requests": n, "edits": len(units), "conflict": sorted(conflict),
        "whole_set": {"reverted": sorted(conflict), "kept": len(units) - len(conflict), "verdict": whole_res.verdict},
        "corrective": [{"reverted": o.revert, "kept": o.kept, "verdict": o.verdict} for o in rep.options],
        "tests_run": rep.tests_run,
    }


def c2_sampling(seeds: int = 10, production: int = 20000) -> dict[str, Any]:
    runs = []
    for seed in range(seeds):
        r = n17_sampling.run(seed, production=production)
        k = round(r["naive_fraction"] * r["discovery_size"])
        lo, hi = wilson(k, r["discovery_size"])
        w = r["weighted"]
        runs.append({"seed": seed, "true": r["true_rate"], "naive": r["naive_fraction"], "wilson": [lo, hi],
                     "naive_covered": lo <= r["true_rate"] <= hi, "weighted": w["estimate"], "weighted_ci": w["ci95"],
                     "weighted_covered": r["covered"]})
    return {
        "seeds": seeds, "production": production, "runs": runs,
        "naive_bias_pp": statistics.fmean(x["naive"] - x["true"] for x in runs) * 100,
        "weighted_bias_pp": statistics.fmean(x["weighted"] - x["true"] for x in runs) * 100,
        "naive_coverage": sum(x["naive_covered"] for x in runs),
        "weighted_coverage": sum(x["weighted_covered"] for x in runs),
        "mean_true_rate": statistics.fmean(x["true"] for x in runs),
    }


def _single_request_n19(n: int = 50) -> int:
    """Replay N19's requests once each with no faults; count decision differences."""
    reqs = [{"payment_id": r["payment_id"], "score_hint": 0.2} for r in state_scenarios.data.traffic(n)]
    base = state_scenarios.snap("resilience", {"risk_model": {"attempts": 1, "timeout_ms": 300, "backoff_ms": 100}}, 4)
    cand = state_scenarios.snap("resilience", {"risk_model": {"attempts": 3, "timeout_ms": 300, "backoff_ms": 100}}, 5)
    handler = state_scenarios.fraud_check.handler
    return sum(run_with_faults(handler, r, base, None)["body"] != run_with_faults(handler, r, cand, None)["body"]
               for r in reqs)


def c3_sequences() -> dict[str, Any]:
    n18 = state_scenarios.n18()
    n19 = state_scenarios.n19()
    n19_single = _single_request_n19()
    return {
        "N18": {"single_request_differences": n18["single_request_differences"],
                "single_request": "caught" if n18["single_request_differences"] else "missed",
                "sequences": "caught" if n18["verdict"] == "BLOCKED" else "missed",
                "sequences_verdict": n18["verdict"], "of": n18["sequences"]},
        "N19": {"single_request_differences": n19_single,
                "single_request": "caught" if n19_single else "missed",
                "faults": "caught" if n19["verdict"] == "BLOCKED" else "missed",
                "faults_verdict": n19["verdict"],
                "checks": sorted({f"{r['plan']}: {r['check']}" for r in n19["reasons"]})},
    }


# ---- C4: duplicate deployments under ambiguous StartDeployment responses (N26) ----------------

def _c4_v03_deploy(appconfig: Any, version: Any) -> int:
    """v0.3: a conditional action record (one action at a time), StartDeployment, and on a
    timeout one blind retry. No reconciliation: it can't tell whether the first call landed."""
    for attempt in range(2):
        latest = appconfig.latest_deployment_number(APP, "prod")
        try:
            return appconfig.start_deployment(app=APP, env="prod", profile=PROFILE, version=version,
                                              strategy="lin20-5m", description=f"v0.3 attempt {attempt}",
                                              latest_deployment_number=latest)
        except Exception as exc:
            if type(exc).__name__ in DEFINITE_REFUSALS or attempt == 1:
                return -1
    return -1


def _other_lands_then_timeout(appconfig: Any):
    original = appconfig.start_deployment
    state = {"first": True}

    def start(**kw):
        if state["first"]:
            state["first"] = False
            appconfig.deployments.setdefault((APP, "prod"), []).append(
                {"DeploymentNumber": appconfig.latest_deployment_number(APP, "prod") + 1,
                 "Description": "someone else's deployment", "State": "COMPLETE"})
            raise TimeoutError("read timed out")
        return original(**kw)
    return start


C4_CASES = {
    "no fault": [],
    "timeout after AppConfig accepted": ["timeout_after"],
    "timeout before reaching AppConfig": ["timeout_before"],
    "another deployment lands, then timeout": "other",
}


def c4_reconciliation() -> dict[str, Any]:
    """Both arms run against the same fake AppConfig with Stage 2 detached, so only the
    deploy path differs (Stage 2's single-use intent is a separate, later defence)."""
    rows = {}
    for case, faults in C4_CASES.items():
        out = {}
        for arm in ("C4 v0.3 retry, no reconciliation", "Kasauti broker with reconciliation"):
            w = build_world()
            w.appconfig.extension = None
            if faults == "other":
                w.appconfig.start_deployment = _other_lands_then_timeout(w.appconfig)
            else:
                w.appconfig.faults = list(faults)
            if arm.startswith("C4"):
                _c4_v03_deploy(w.appconfig, 43)
                final = "done"
            else:
                final = w.deploy(w.v43, 43).state
            ours = [d for d in w.appconfig.deployments.get((APP, "prod"), [])
                    if "someone else" not in d.get("Description", "")]
            out[arm] = {"deployments_of_v43": len(ours), "duplicates": max(0, len(ours) - 1), "final_state": final}
        rows[case] = out
    return {"cases": rows, "duplicates": {arm: sum(r[arm]["duplicates"] for r in rows.values())
                                          for arm in next(iter(rows.values()))}}


# ---- C5: recoveries wrongly marked verified (N25) ---------------------------------------------

def _v03_recovery(window_seconds: int, failures: int) -> str:
    """v0.3: recovered if the error metric sat at the baseline (0 here) for 10 minutes."""
    return "VERIFIED" if window_seconds >= 600 and failures == 0 else "RECOVERY_UNVERIFIED"


def c5_recovery(seeds: int = 10) -> dict[str, Any]:
    """SIMULATED post-rollback traffic: each request fails with a residual rate (0 = truly
    recovered). Both rules see the same 10-minute window of counts."""
    import random

    volumes, residuals = (40, 120, 300, 1000), (0.0, 0.02, 0.05)
    rows = []
    for requests in volumes:
        for rate in residuals:
            counts = {"cases": 0, "v03_verified": 0, "kasauti_verified": 0}
            for seed in range(seeds):
                rng = random.Random(f"c5-{requests}-{rate}-{seed}")
                failures = sum(rng.random() < rate for _ in range(requests))
                k = check_recovery(window_seconds=600, poll_interval_seconds=60, missing_datapoints=0,
                                   affected_classes=["payments"],
                                   class_metrics={"payments": {"requests": requests, "failures": failures}},
                                   target_requests=requests, total_requests=requests)
                counts["cases"] += 1
                counts["v03_verified"] += _v03_recovery(600, failures) == "VERIFIED"
                counts["kasauti_verified"] += k["verdict"] == "VERIFIED"
            rows.append({"requests": requests, "residual_rate": rate, **counts})
    bad = [r for r in rows if r["residual_rate"] > 0]
    good = [r for r in rows if r["residual_rate"] == 0]
    n25 = check_recovery(window_seconds=600, poll_interval_seconds=60, missing_datapoints=0,
                         affected_classes=["payments"], class_metrics={"payments": {"requests": 40, "failures": 0}},
                         target_requests=40, total_requests=40)
    return {
        "seeds": seeds, "rows": rows,
        "n25": {"v03": _v03_recovery(600, 0), "kasauti": n25["verdict"],
                "message": n25["classes"]["payments"]["message"]},
        "not_recovered": {"cases": sum(r["cases"] for r in bad), "v03_wrongly_verified": sum(r["v03_verified"] for r in bad),
                          "kasauti_wrongly_verified": sum(r["kasauti_verified"] for r in bad)},
        "recovered": {"cases": sum(r["cases"] for r in good), "v03_verified": sum(r["v03_verified"] for r in good),
                      "kasauti_verified": sum(r["kasauti_verified"] for r in good)},
    }


# ---- C6: generated-only findings never block (N14 + benign set) -------------------------------

def _benign_access_policies() -> dict[str, dict[str, Any]]:
    """Access-policy changes a reviewer would accept (SIMULATED): none gives admin to a role
    outside the allowlist."""
    out = {}
    p = admin_authorizer.policy_v1()
    p["roles"]["ops-team"]["regions"] = ["IN", "SG"]
    out["ops-team gains SG"] = p
    p = admin_authorizer.policy_v1()
    p["roles"]["contractor"] = {"regions": ["IN"], "admin": False}
    out["contractor added without admin"] = p
    p = admin_authorizer.policy_v1()
    p["admin_actions"] = ["refund_override"]
    out["limit_raise no longer an admin action"] = p
    p = admin_authorizer.policy_v1()
    p["roles"]["support"]["regions"] = ["*"]
    out["support (no admin) in any region"] = p
    p = admin_authorizer.policy_v1()
    p["roles"]["auditor"] = {"regions": ["*"], "admin": False}
    out["auditor added without admin"] = p
    return out


def _harmful_access_policies() -> dict[str, dict[str, Any]]:
    out = {"N14 contractor admin from anywhere": admin_authorizer.policy_v2_contractor()}
    p = admin_authorizer.policy_v1()
    p["roles"]["contractor"] = {"regions": ["IN"], "admin": True}
    out["contractor admin in IN"] = p
    p = admin_authorizer.policy_v1()
    p["roles"]["support"]["admin"] = True
    out["support becomes admin"] = p
    return out


def c6_generated() -> dict[str, Any]:
    rows = []
    for harmful, policies in ((True, _harmful_access_policies()), (False, _benign_access_policies())):
        for name, policy in policies.items():
            r = state_scenarios.n14(policy)
            generated_blocks = r["verdict"] == "BLOCKED"
            rows.append({"change": name, "harmful": harmful, "recorded_verdict": r["recorded_verdict"],
                         "generated_verdict": r["verdict"],
                         "c6_blocks": r["recorded_verdict"] == "BLOCKED",     # generated findings never block
                         "kasauti_blocks": r["recorded_verdict"] == "BLOCKED" or generated_blocks})
    harmful = [r for r in rows if r["harmful"]]
    benign = [r for r in rows if not r["harmful"]]
    return {
        "rows": rows,
        "harmful": len(harmful), "benign": len(benign),
        "c6_harmful_passed": sum(not r["c6_blocks"] for r in harmful),
        "kasauti_harmful_passed": sum(not r["kasauti_blocks"] for r in harmful),
        "c6_benign_blocked": sum(r["c6_blocks"] for r in benign),
        "kasauti_benign_blocked": sum(r["kasauti_blocks"] for r in benign),
    }


def run_components(quick: bool = False) -> dict[str, Any]:
    return {
        "C1": c1_repair(n=300 if quick else 2000),
        "C2": c2_sampling(seeds=2 if quick else 10, production=4000 if quick else 20000),
        "C3": c3_sequences(),
        "C4": c4_reconciliation(),
        "C5": c5_recovery(seeds=3 if quick else 10),
        "C6": c6_generated(),
    }
