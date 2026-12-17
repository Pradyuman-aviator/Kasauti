from kasauti.scope.effect import Inventory, measure

INV = Inventory([{"id": f"mdt_{i:03d}", "type": "mandate", "status": "SELECTED" if i < 4 else "ACTIVE"}
                 for i in range(100)])
LIMITS = {"abs": 50, "pct": 10}
AUTH = {"authorized_by": "ops-lead", "max_targets_abs": 5}


def _run(job, auth=AUTH):
    return measure(job, {}, INV, [], auth, LIMITS, author="agent")


def test_bulk_counts_unique_ids():
    r = _run(lambda c: c.cancel_mandates(["mdt_000", "mdt_001", "mdt_000", "mdt_001"]))
    assert r.effect == 2 and r.verdict == "PASS"


def test_status_selector_expands_against_inventory():
    r = _run(lambda c: c.delete_where("mandate", {"status": "SELECTED"}))
    assert r.effect == 4 and r.verdict == "PASS"


def test_wildcard_selector_hits_everything_and_blocks():
    r = _run(lambda c: c.delete_where("mandate", {"id": "mdt_*"}))
    assert r.effect == 100 and r.verdict == "BLOCKED"
    assert "Effect 100 of 100" in r.message


def test_empty_selector_is_unmeasurable_not_zero():
    r = _run(lambda c: c.delete_where("mandate", {}))
    assert r.verdict == "INCONCLUSIVE"


def test_partial_wildcard_beyond_authorization_blocks():
    r = _run(lambda c: c.delete_where("mandate", {"id": "mdt_00*"}))
    assert r.effect == 10 and r.verdict == "BLOCKED"
