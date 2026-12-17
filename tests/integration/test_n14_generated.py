from demo.chillar_pay import admin_authorizer as aa
from demo.state_scenarios import n14
from kasauti.compare.contract import Contract
from kasauti.configaccess import get_config
from kasauti.generate.counterfactual import generate, metamorphic_cases, verify_generated
from kasauti.verify.engine import VerifyInput


def test_recorded_passes_but_generated_counterexample_blocks():
    r = n14()
    assert r["recorded_verdict"] == "PASS" and r["verdict"] == "BLOCKED"
    b = r["blocking"][0]
    assert b["id"] == "admin-only-for-allowlisted-roles"
    assert all(b["conditions"].values())
    assert b["counterexample"]["role"] == "contractor" and "region" in b["counterexample"]


def test_control_precondition_violating_request_does_not_block():
    cand = aa.policy_v1()
    cand["roles"]["root"] = {"regions": ["*"], "admin": True}     # root is not in the HR directory
    r = n14(policy_candidate=cand)
    assert r["verdict"] != "BLOCKED" and r["discarded_invalid"] > 0


def test_structured_candidate_values_can_extend_the_domain():
    domain = {"labels": [["baseline"]]}
    candidate = {"labels": [["baseline"], ["candidate"]]}
    assert [r["labels"] for r in generate(domain, candidate)] == [["baseline"], ["candidate"]]


def test_seeded_property_generation_is_unique_on_an_enormous_domain():
    domain = {f"field_{i}": [False, True] for i in range(80)}
    first = generate(domain, seed=19, limit=12)
    assert first == generate(domain, seed=19, limit=12)
    assert first != generate(domain, seed=20, limit=12)
    assert len({case["id"] for case in first}) == 12
    assert all(set(case) - {"id"} == set(domain) for case in first)
    assert generate({"empty": []}, seed=19) == []


def test_metamorphic_variants_do_not_mutate_seed_or_share_state():
    def append_region(seed):
        seed["regions"].append("SG")
        return seed

    seed = {"id": "original", "regions": ["IN"]}
    cases = metamorphic_cases([seed], [append_region, append_region], limit=2)
    assert [case["regions"] for case in cases] == [["IN", "SG"], ["IN", "SG"]]
    assert cases[0]["id"] != cases[1]["id"]
    assert seed == {"id": "original", "regions": ["IN"]}


def test_minimized_generated_witness_remains_reliable_on_baseline():
    def handler(request, context):
        candidate = get_config("demo")["candidate"]
        if not candidate:
            assert "essential" in request
        return {"body": {"safe": not candidate}}

    contract = Contract.from_dict({
        "profile": "demo",
        "consumer": "demo",
        "invariants": [{
            "id": "must-be-safe",
            "rule": "safe == true",
            "category": "correctness",
            "overridable": False,
            "blocks_on_generated": True,
        }],
    })
    inp = VerifyInput(handler, "demo", {"candidate": False}, {"candidate": True}, [], contract)
    result = verify_generated(inp, [{"essential": 1, "extra": "remove me"}])
    assert result["verdict"] == "BLOCKED"
    assert result["blocking"][0]["counterexample"] == {"essential": 1}


def test_shrunk_counterexample_requires_three_reproductions():
    shrunk_attempts = 0

    def handler(request, context):
        nonlocal shrunk_attempts
        candidate = get_config("demo")["candidate"]
        if not candidate:
            return {"body": {"safe": True}}
        if "guard" in request:
            return {"body": {"safe": False}}
        shrunk_attempts += 1
        return {"body": {"safe": shrunk_attempts % 2 == 0}}

    contract = Contract.from_dict({
        "profile": "demo",
        "consumer": "demo",
        "invariants": [{
            "id": "must-be-safe",
            "rule": "safe == true",
            "category": "correctness",
            "overridable": False,
            "blocks_on_generated": True,
        }],
    })
    inp = VerifyInput(handler, "demo", {"candidate": False}, {"candidate": True}, [], contract)
    result = verify_generated(inp, [{"payment_id": "sample", "guard": True}])
    assert result["verdict"] == "BLOCKED"
    assert result["blocking"][0]["counterexample"]["guard"] is True
    assert shrunk_attempts >= 2
