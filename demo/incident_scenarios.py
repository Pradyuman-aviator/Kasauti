"""SIMULATED investigation and rollback scenarios; no AWS calls."""
from copy import deepcopy

from demo.gate_world import APP, PROFILE, as_bytes, build_world
from kasauti.compare.contract import Contract
from kasauti.configaccess import get_config
from kasauti.investigate.recover import check_recovery
from kasauti.investigate.target import prove_target
from kasauti.investigate.workflow import investigate
from kasauti.verify.engine import VerifyInput, verify
from kasauti.verify.local_replay import snapshot


def current(request, context=None):
    config = get_config(PROFILE)
    bad = request.get("poison") or request.get("dependency_error") or (
        request.get("incident") and (config["bad"] or request.get("code_bug")))
    return {"statusCode": 503 if request.get("dependency_error") else 200, "body": {"failed": bool(bad)}}


def previous(request, context=None):
    request = {**request, "code_bug": False}
    return current(request, context)


def capsules(**flags):
    return [{"request": {"id": f"incident_{i}", "incident": True, **flags}, "failed": True}
            for i in range(5)]


def configs():
    return {"post-change": snapshot(PROFILE, {"bad": True}, 42),
            "last-proven-good": snapshot(PROFILE, {"bad": False}, 40)}


def history():
    return [{"version": 41, "snapshot": snapshot(PROFILE, {"bad": True}, 41)},
            {"version": 40, "snapshot": snapshot(PROFILE, {"bad": False}, 40)}]


def metrics(requests=300):
    return {"window_seconds": 600, "poll_interval_seconds": 60, "missing_datapoints": 0,
            "affected_classes": ["payments"], "class_metrics": {"payments": {"requests": requests, "failures": 0}},
            "target_requests": requests, "total_requests": requests}


def run_incident():
    world = build_world()
    for entry in history():
        world.appconfig.contents[(APP, PROFILE, entry["version"])] = as_bytes(entry["snapshot"][PROFILE]["data"])
    regression = [{"id": "ordinary", "incident": False}]
    snaps = configs()
    result = investigate(
        capsules(), snaps, {"current": current, "previous": previous}, history(), regression,
        broker=world.broker, attest_target=lambda content, version, purpose: world.attest(
            content, version, strategy="AllAtOnce", purpose=purpose),
        deployment={"app": APP, "env": "prod", "profile": PROFILE,
                    "strategy_id": "AllAtOnce", "deployer": "role/investigator"},
        metrics=metrics(),
    )
    contract = Contract.from_dict({
        "profile": PROFILE, "consumer": "incident", "critical": True,
        "fields": {"$.failed": {"comparator": "exact", "critical": True}},
        "invariants": [{"id": "no-failure", "rule": "failed == false"}],
    })
    result["second_push"] = verify(VerifyInput(
        handler=current, profile=PROFILE, baseline={"bad": False}, candidate={"bad": True},
        corpus=regression, contract=contract,
    )).record
    result["deployment"] = world.appconfig.get_deployment(APP, "prod", 1)
    result["regression_corpus"] = regression
    return result


def run_investigation_scenario(name):
    snaps, items = configs(), capsules()
    if name == "S4":
        items = capsules(code_bug=True)
        snaps["post-change"] = deepcopy(snaps["last-proven-good"])
    elif name == "S5":
        items = capsules(dependency_error=True)
        for item in items:
            item["dependency_errors"] = [{"status": 503}]
    elif name == "S11":
        items = capsules(poison=True)
    if name in ("S4", "S5", "S11"):
        world = build_world()
        result = investigate(items, snaps, {"current": current, "previous": previous}, history(), [],
                             broker=world.broker, attest_target=world.attest, deployment={}, metrics=metrics())
        result["deployment_calls"] = world.appconfig.calls
    elif name == "S9":
        result = prove_target(items, [{"id": "ordinary"}], history(), current)
    elif name == "N25":
        result = check_recovery(**metrics(40))
    elif name == "INCIDENT":
        result = run_incident()
    else:
        raise ValueError(name)
    result["label"] = "SIMULATED"
    print(f"{name} (SIMULATED):", result.get("verdict", result.get("matrix", {}).get("verdict")))
    if name == "N25":
        print("SIMULATED:", result["classes"]["payments"]["message"])
    if name in ("S9", "INCIDENT"):
        for entry in (result["target"] if name == "INCIDENT" else result)["walk"]:
            print("SIMULATED:", entry["message"])
    if name == "INCIDENT":
        print("SIMULATED: rollback", result["action"], "recovery", result["recovery"]["verdict"],
              "second push", result["second_push"]["verdict"])
    return result
