import pytest

from demo.state_scenarios import n18, n19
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
