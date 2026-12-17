import pytest

from demo.state_scenarios import n18, n19
from kasauti import io
from kasauti.configaccess import get_config
from kasauti.sequences.replay import StateInvariant, reconstruct_sequences, verify_sequences
from kasauti.sequences.store import ConditionalCheckFailed, Table, Unsupported


def test_n18_only_sequence_replay_catches_double_credit():
    r = n18(n=50)
    assert r["verdict"] == "BLOCKED" and r["reasons"][0]["id"] == "one-credit-per-payment"
    assert r["single_request_differences"] == 0


def test_n19_retry_layers_multiply_and_block():
    r = n19(n=10)
    assert r["verdict"] == "BLOCKED"
    w = r["worst"]["risk-model-timeouts"]
    assert (w["baseline_attempts"], w["candidate_attempts"]) == (3, 9)


def test_store_conditions_and_unsupported():
    t = Table("pk")
    t.put_item({"pk": 1, "v": "a"}, condition="attribute_not_exists(pk)")
    with pytest.raises(ConditionalCheckFailed):
        t.put_item({"pk": 1, "v": "b"}, condition="attribute_not_exists(pk)")
    t.update_item({"pk": 1}, {"v": "c"}, condition="v = :x", values={":x": "a"})
    assert t.get_item({"pk": 1})["v"] == "c"
    with pytest.raises(Unsupported):
        t.put_item({"pk": 2}, condition="size(v) > 3")


def test_sequence_reconstruction_preserves_arrival_order_with_interleaved_ids():
    steps = [("start", {"correlation": "a"}), ("start", {"correlation": "b"}), ("finish", {"correlation": "a"})]
    assert reconstruct_sequences(steps, "correlation") == [[steps[0], steps[2]], [steps[1]]]
    with pytest.raises(Unsupported, match="correlation key"):
        reconstruct_sequences([("finish", {})], "correlation")


def test_emulator_distinguishes_missing_null_and_boolean_conditions():
    t = Table("pk")
    t.put_item({"pk": "a", "flag": True, "null": None})
    with pytest.raises(Unsupported, match="value is missing"):
        t.update_item({"pk": "a"}, {"ok": True}, "null = :value")
    with pytest.raises(ConditionalCheckFailed):
        t.update_item({"pk": "a"}, {"ok": True}, "absent = :value", {":value": None})
    with pytest.raises(ConditionalCheckFailed):
        t.update_item({"pk": "a"}, {"ok": True}, "flag = :value", {":value": 1})
    t.update_item({"pk": "a"}, {"ok": True}, "null = :value", {":value": None})
    assert t.get_item({"pk": "a"})["ok"] is True


def test_emulator_copies_updates_and_queries_numeric_sort_keys_in_order():
    t = Table("pk", "sk")
    t.put_item({"pk": "a", "sk": 10})
    t.put_item({"pk": "a", "sk": 2})
    values = {"nested": [1]}
    t.update_item({"pk": "a", "sk": 2}, values)
    values["nested"].append(2)
    assert t.query("a") == [{"pk": "a", "sk": 2, "nested": [1]}, {"pk": "a", "sk": 10}]
    with pytest.raises(Unsupported, match="cannot update primary key"):
        t.update_item({"pk": "a", "sk": 2}, {"sk": 3})
    with pytest.raises(Unsupported, match="primary key attributes are required"):
        t.put_item({"pk": "a"})


def test_sequence_flags_new_violating_key_even_if_baseline_has_another_violation():
    def handler(request, context):
        ledger = io.table("ledger")
        for key in get_config("demo")["duplicate_keys"]:
            for index in range(2):
                ledger.put_item({"payment": key, "entry": index})
        return {"body": {}}

    baseline = {"demo": {"data": {"duplicate_keys": ["old"]}}}
    candidate = {"demo": {"data": {"duplicate_keys": ["old", "new"]}}}
    result = verify_sequences(
        [[("handler", {})]], {"handler": handler}, baseline, candidate,
        {"ledger": ("payment", "entry")}, set(), [StateInvariant("one-payment", "ledger", "payment", 1)]
    )
    assert result["verdict"] == "BLOCKED"
    assert result["reasons"][0]["id"] == "one-payment"
