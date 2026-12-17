from copy import deepcopy
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from demo.scenarios_local import run_scenario
from kasauti.configaccess import get_config
from kasauti.decay.check import blocks_activation, check_dormant
from kasauti.refs.check import Boto3Resolver, InMemoryResolver, check_references

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_n21_and_n23():
    decay = run_scenario("N21")
    versions = decay["decay"]["payments.degraded_mode"]
    assert versions["v17"]["status"] == "WORKS"
    assert versions["v18"]["status"] == "BROKEN"
    assert "KeyError" in versions["v18"]["evidence"][0]["response"]["outcome"]["exception"]
    assert decay["verdict"] == "BLOCKED"
    refs = run_scenario("N23")
    assert [r["effect"] for r in refs["reasons"]] == ["BLOCKED", "BLOCKED", "INCONCLUSIVE"]


def test_forced_config_and_request_are_isolated():
    config = {"switch": {"mode": "off"}}
    corpus = [{"id": "req", "expected": "QUEUE"}]
    original = deepcopy((config, corpus))

    def handler(req, context):
        cfg = get_config("payments")
        assert cfg["switch"]["mode"] == "queue"
        req["mutated"] = True
        return {"body": {"decision": "QUEUE"}}

    spec = [{"path": "$.switch.mode", "value": "queue",
             "expect": "response.decision == request.expected and config.switch.mode == 'queue'"}]
    result = check_dormant({"v17": handler}, "payments", config, spec, corpus)
    assert result["$.switch.mode"]["v17"]["status"] == "WORKS"
    assert (config, corpus) == original
    assert blocks_activation(config, result) is None


@pytest.mark.parametrize(("expect", "corpus", "status"), [
    ("decision == QUEUE", [{}], "BROKEN"),
    ("unknown == QUEUE", [{}], "INCONCLUSIVE"),
    ("decision == QUEUE", [], "INCONCLUSIVE"),
])
def test_decay_uncertainty_and_false_expectations(expect, corpus, status):
    result = check_dormant({"live": lambda r, c: {"body": {"decision": "APPROVE"}}},
                           "p", {}, [{"path": "mode", "value": "queue", "expect": expect}], corpus)
    assert result["mode"]["live"]["status"] == status
    assert blocks_activation({"mode": "off"}, result) is None
    reason = blocks_activation({"mode": "queue"}, result)
    assert (reason is not None) == (status == "BROKEN")


@pytest.mark.parametrize(("days", "status", "expected"), [
    (14, "ISSUED", "PASS"), (13, "ISSUED", "BLOCKED"),
    (30, "PENDING_VALIDATION", "BLOCKED"),
])
def test_certificate_boundary(days, status, expected):
    resolver = InMemoryResolver({("acm_certificate", "cert"):
                                 {"status": status, "not_after": NOW + timedelta(days=days)}})
    result = check_references({"cert": "cert"}, [{"path": "cert", "type": "acm_certificate"}],
                              resolver, [], {}, NOW)
    assert result["verdict"] == expected


def test_all_live_versions_and_missing_compatibility():
    resolver = InMemoryResolver({("http_api", "risk"): {}})
    args = ({"api": {"name": "risk", "api_version": "v3"}}, [{"path": "api", "type": "http_api"}], resolver)
    matrix = {"old": {"risk": ["v2", "v3"]}, "new": {"risk": ["v4"]}}
    assert check_references(*args, ["old"], matrix, NOW)["verdict"] == "PASS"
    assert check_references(*args, ["old", "new"], matrix, NOW)["verdict"] == "BLOCKED"
    assert check_references(*args, ["missing"], matrix, NOW)["verdict"] == "INCONCLUSIVE"
    assert check_references(*args, [], matrix, NOW)["verdict"] == "INCONCLUSIVE"


def test_table_indexes_and_lookup_errors():
    spec = [{"path": "table", "type": "dynamodb_table", "required_indexes": ["by_customer"]}]
    for metadata, expected in [
        ({"indexes": ["by_customer"]}, "PASS"), ({"indexes": []}, "BLOCKED"),
        (RuntimeError("throttled"), "INCONCLUSIVE"), ({}, "INCONCLUSIVE"),
    ]:
        resolver = InMemoryResolver({("dynamodb_table", "table"): metadata})
        assert check_references({"table": "table"}, spec, resolver, [], {}, NOW)["verdict"] == expected


def test_boto_adapter_only_describes():
    acm, dynamodb = Mock(), Mock()
    acm.describe_certificate.return_value = {"Certificate": {"Status": "ISSUED", "NotAfter": NOW}}
    dynamodb.describe_table.return_value = {"Table": {
        "GlobalSecondaryIndexes": [{"IndexName": "global"}],
        "LocalSecondaryIndexes": [{"IndexName": "local"}]}}
    resolver = Boto3Resolver(acm, dynamodb)
    assert resolver.resolve("acm_certificate", "arn")["not_after"] == NOW
    assert resolver.resolve("dynamodb_table", "table")["indexes"] == ["global", "local"]
    assert [call[0] for call in acm.mock_calls] == ["describe_certificate"]
    assert [call[0] for call in dynamodb.mock_calls] == ["describe_table"]
    with pytest.raises(LookupError):
        resolver.resolve("http_api", {"name": "risk"})
