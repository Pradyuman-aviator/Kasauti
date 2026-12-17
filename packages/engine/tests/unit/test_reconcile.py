from kasauti.reconcile import Deployment, ServedRecord, grace_period_s, lpg_eligible, reconcile
from kasauti.reconcile.states import current_deployment

T0 = 1_000_000.0


def rec(version, count, window_end, function="score_payment", klass=None):
    return ServedRecord(function, "7", "risk-features", version, count, window_end, klass)


def kinds(ms):
    return {(m.kind, m.severity, m.version) for m in ms}


def test_grace_period_is_two_polls_plus_longest_cache_ttl():
    assert grace_period_s() == 90
    assert grace_period_s(45, 1800) == 1890


def test_all_four_states_agree_gives_no_mismatch():
    ms = reconcile(43, {42, 43}, [Deployment(42, T0 - 9000, 1), Deployment(43, T0, 2)],
                   [rec(43, 500, T0 + 120)], now=T0 + 200)
    assert ms == []


def test_desired_not_validated_is_info():
    ms = reconcile(44, {43}, [Deployment(43, T0, 1)], [rec(43, 10, T0 + 100)], now=T0 + 200)
    assert ("desired_not_validated", "info", "44") in kinds(ms)
    assert not any(m.is_alert for m in ms)


def test_deployed_without_attestation_is_a_gate_incident():
    ms = reconcile(None, {42}, [Deployment(42, T0 - 900, 1), Deployment(66, T0, 2)], [], now=T0 + 10)
    alert = next(m for m in ms if m.kind == "deployed_without_attestation")
    assert alert.is_alert and alert.version == "66" and "GATE INCIDENT" in alert.message
    assert alert.detail["deployment"] == 2


def test_deployments_before_since_are_not_checked_for_attestations():
    ms = reconcile(None, {43}, [Deployment(41, T0 - 900, 1), Deployment(43, T0, 2)], [], now=T0 + 10,
                   since=T0 - 100)
    assert not any(m.kind == "deployed_without_attestation" for m in ms)


def test_validated_not_deployed_is_info():
    ms = reconcile(44, {43, 44}, [Deployment(43, T0, 1)], [rec(43, 10, T0 + 100)], now=T0 + 200)
    assert ("validated_not_deployed", "info", "44") in kinds(ms)


def test_versions_compare_as_strings():
    ms = reconcile("43", {43}, [Deployment("43", T0, 1)], [rec(43, 10, T0 + 100)], now=T0 + 200)
    assert ms == []


def test_within_grace_served_is_not_judged():
    ms = reconcile(43, {42, 43}, [Deployment(42, T0 - 900, 1), Deployment(43, T0, 2)],
                   [rec(42, 100, T0 + 60)], now=T0 + 60, cache_ttl_s=1800)
    assert kinds(ms) == {("within_grace", "info", "43")}


def test_served_lags_deployed_after_grace_alerts_and_blocks_lpg():
    served = [rec(42, 990, T0 + 1900), rec(43, 10, T0 + 1900)]
    ms = reconcile(43, {42, 43}, [Deployment(42, T0 - 900, 1), Deployment(43, T0, 2)], served,
                   now=T0 + 2000, cache_ttl_s=1800)
    alert = next(m for m in ms if m.kind == "served_lags_deployed")
    assert alert.is_alert and "v42 on 990" in alert.message and "Not LPG-eligible" in alert.message
    assert alert.detail["lpg"]["eligible"] is False


def test_records_inside_the_grace_window_are_ignored():
    served = [rec(42, 1000, T0 + 60), rec(43, 500, T0 + 200)]
    ms = reconcile(43, {42, 43}, [Deployment(42, T0 - 900, 1), Deployment(43, T0, 2)], served, now=T0 + 300)
    assert ms == []


def test_no_telemetry_after_grace_is_info_and_not_lpg():
    ms = reconcile(43, {43}, [Deployment(43, T0, 1)], [], now=T0 + 1000)
    assert kinds(ms) == {("no_served_telemetry", "info", "43")}
    assert not lpg_eligible(43, T0, [], now=T0 + 1000)


def test_served_never_deployed_alerts():
    served = [rec(43, 500, T0 + 200), rec(40, 3, T0 + 200, function="refund")]
    ms = reconcile(43, {43}, [Deployment(43, T0, 1)], served, now=T0 + 300)
    alert = next(m for m in ms if m.kind == "served_never_deployed")
    assert alert.version == "40" and alert.detail == {"requests": 3, "functions": ["refund:7"]}
    # 40 also drags the refund class below 99%
    assert ("served_lags_deployed", "alert", "43") in kinds(ms)


def test_lpg_needs_99_percent_in_each_class():
    served = [rec(43, 995, T0 + 200, klass="UPI"), rec(42, 5, T0 + 200, klass="UPI"),
              rec(43, 97, T0 + 200, klass="CARD"), rec(42, 3, T0 + 200, klass="CARD")]
    d = lpg_eligible(43, T0, served, now=T0 + 300)
    assert not d and d.shares["UPI"]["share"] == 0.995 and d.shares["CARD"]["share"] == 0.97
    assert any("class CARD" in r for r in d.reasons) and not any("class UPI" in r for r in d.reasons)
    ok = lpg_eligible(43, T0, served[:2], now=T0 + 300)
    assert ok and ok.reasons == []


def test_lpg_affected_class_without_traffic_is_not_proven():
    d = lpg_eligible(43, T0, [rec(43, 100, T0 + 200, klass="UPI")], now=T0 + 300, classes=["UPI", "NETBANKING"])
    assert not d and d.reasons == ["class NETBANKING: no requests reported after the grace period"]


def test_lpg_refused_inside_grace():
    d = lpg_eligible(43, T0, [rec(43, 100, T0 + 10)], now=T0 + 30)
    assert not d and "grace period not over" in d.reasons[0]


def test_stragglers_above_threshold_are_info_only():
    served = [rec(43, 999, T0 + 200), rec(42, 1, T0 + 200)]
    ms = reconcile(43, {42, 43}, [Deployment(42, T0 - 900, 1), Deployment(43, T0, 2)], served, now=T0 + 300)
    assert kinds(ms) == {("served_stragglers", "info", "43")}


def test_current_deployment_is_the_last_completed():
    assert current_deployment([Deployment(43, T0, 5), Deployment(42, T0 - 10, 4)]).version == 43
    assert current_deployment([]) is None


def test_mismatch_json_round_trip():
    ms = reconcile(None, set(), [Deployment(66, T0, 1)], [], now=T0 + 10)
    assert ms[0].to_json()["kind"] == "deployed_without_attestation"
