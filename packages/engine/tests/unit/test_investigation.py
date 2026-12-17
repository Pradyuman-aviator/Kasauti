from copy import deepcopy

import pytest

from demo.gate_world import APP, PROFILE, as_bytes, build_world
from demo.incident_scenarios import capsules, configs, current, history, metrics, previous
from demo.scenarios_local import run_scenario
from kasauti.attest.dsse import Envelope
from kasauti.attest.verifier import verify_signature
from kasauti.configaccess import get_config
from kasauti.investigate.matrix import investigate_matrix
from kasauti.investigate.recover import check_recovery, rollback_grade
from kasauti.investigate.target import prove_target
from kasauti.investigate.workflow import investigate


@pytest.mark.parametrize(("scenario", "verdict"), [
    ("S4", "CODE_PROVEN"), ("S5", "DEPENDENCY_SUSPECTED"), ("S11", "REQUEST_DEPENDENT"),
])
def test_no_config_rollback(scenario, verdict):
    result = run_scenario(scenario)
    assert result["matrix"]["verdict"] == verdict
    assert result["action"] == "NO_ROLLBACK"
    assert result["deployment_calls"] == 0


def test_target_walk_and_full_incident():
    walk = run_scenario("S9")
    assert walk["target"]["version"] == 40
    assert [step["proven"] for step in walk["walk"]] == [False, True]
    result = run_scenario("INCIDENT")
    assert result["matrix"]["verdict"] == "DATA_PROVEN"
    assert result["grade"]["verdict"] == "AUTOMATIC"
    assert result["deployment"]["ConfigurationVersion"] == 40
    assert result["action"] == "SUBMITTED"
    assert result["recovery"]["verdict"] == "VERIFIED"
    assert result["second_push"]["verdict"] == "BLOCKED"
    assert len(result["regression_corpus"]) == 6


def test_target_checks_regressions_and_escalates():
    def handler(req, ctx):
        return {"body": {"failed": req.get("regression", False)}}
    result = prove_target(capsules(), [{"regression": True}], history(), handler)
    assert result["verdict"] == "ESCALATE"
    assert len(result["walk"]) == 2
    assert all(not row["proven"] for row in result["walk"])


def test_matrix_three_runs_isolation_and_interaction():
    calls = []

    def new(req, ctx):
        calls.append(req["id"])
        config = get_config(PROFILE)
        bad = config["bad"]
        req["id"] = "mutated"
        config["bad"] = False
        return {"body": {"failed": bad}}

    items, snaps = capsules(), configs()
    before = deepcopy((items, snaps))
    result = investigate_matrix(items, snaps, {"current": new, "previous": lambda r, c: {"body": {"failed": False}}})
    assert result["verdict"] == "INTERACTION"
    assert len(calls) == 30
    assert (items, snaps) == before


def test_90_percent_is_not_rollback_grade():
    items = [{"request": {"id": i, "incident": i < 18}, "failed": i < 18} for i in range(20)]
    matrix = investigate_matrix(items, configs(), {"current": current, "previous": previous})
    assert matrix["verdict"] == "DATA_PROVEN"
    target = prove_target(items, [], history(), current)
    grade = rollback_grade(matrix, target)
    assert grade["verified"] == 18
    assert grade["verdict"] == "HUMAN_REQUIRED"


def test_too_few_and_unstable_capsules():
    assert investigate_matrix(capsules()[:4], configs(), {"current": current, "previous": previous})["verdict"] == "INCONCLUSIVE"
    calls = 0

    def unstable(req, ctx):
        nonlocal calls
        calls += 1
        return {"body": {"failed": calls % 2 == 0}}

    result = investigate_matrix(capsules(), configs(), {"current": unstable, "previous": previous})
    assert result["verdict"] == "INCONCLUSIVE"
    assert not result["stable"]


def test_replay_exception_is_uncertainty():
    from kasauti.capture.tape import TapeMiss

    def miss(req, ctx):
        raise TapeMiss("no tape")
    result = investigate_matrix(capsules(), configs(), {"current": miss, "previous": miss})
    assert result["verdict"] == "INCONCLUSIVE"


@pytest.mark.parametrize("change", [
    {"window_seconds": 599}, {"poll_interval_seconds": 301}, {"missing_datapoints": 1},
    {"target_requests": 296}, {"total_requests": 0}, {"class_metrics": {}},
    {"class_metrics": {"payments": {"requests": 300, "failures": 1}}},
    {"affected_classes": ["payments", "another"]},
    {"window_seconds": float("nan")}, {"target_requests": float("nan")},
    {"class_metrics": {"payments": {"requests": float("nan"), "failures": 0}}},
    {"class_metrics": {"payments": {"requests": 300}}},
])
def test_recovery_requirements(change):
    args = {**metrics(), **change}
    assert check_recovery(**args)["verdict"] == "RECOVERY_UNVERIFIED"


def test_recovery_boundary_and_n25():
    args = metrics()
    args["target_requests"] = 297
    assert check_recovery(**args)["verdict"] == "VERIFIED"
    result = run_scenario("N25")
    assert result["verdict"] == "RECOVERY_UNVERIFIED"
    assert result["classes"]["payments"]["message"] == "40 seen, 300 needed"
    assert check_recovery(**metrics(), p_max=.02)["classes"]["payments"]["needed"] == 150


def test_signed_rollback_attestation_and_broker_refusal():
    for refuse in (False, True):
        world = build_world()
        for entry in history():
            world.appconfig.contents[(APP, PROFILE, entry["version"])] = as_bytes(entry["snapshot"][PROFILE]["data"])
        if refuse:
            world.deps.env_policy["prod"]["rollback_only"] = []
        regression = []
        result = investigate(
            capsules(), configs(), {"current": current, "previous": previous}, history(), regression,
            broker=world.broker,
            attest_target=lambda content, version, purpose, world=world: world.attest(
                content, version, strategy="AllAtOnce", purpose=purpose),
            deployment={"app": APP, "env": "prod", "profile": PROFILE,
                        "strategy_id": "AllAtOnce", "deployer": "role/investigator"},
            metrics=metrics(),
        )
        if refuse:
            assert result["action"] == "ESCALATE"
            assert not regression
            assert world.appconfig.calls == 0
        else:
            att_id, envelope = next(value for value in world.deps.attestations.values()
                                    if value[0] == result["attestation"])
            statement = verify_signature(Envelope.from_json(envelope), world.deps.public_key)
            assert statement["predicate"]["purpose"] == "rollback"
            assert world.appconfig.calls == 1


def test_duplicate_capsules_cannot_authorize_rollback():
    world = build_world()
    result = investigate(
        [capsules()[0]] * 5, configs(), {"current": current, "previous": previous}, history(), [],
        broker=world.broker, attest_target=world.attest, deployment={}, metrics=metrics())
    assert result["matrix"]["verdict"] == "INCONCLUSIVE"
    assert world.appconfig.calls == 0
