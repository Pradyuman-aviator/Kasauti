from demo import scope_scenarios as sc
from demo.chillar_pay import nightly_cleanup
from demo.scenarios_local import n2_input
from kasauti.scope.effect import measure
from kasauti.scopeguard.guard import MemoryBudgetStore, ScopeGuard
from kasauti.verify.engine import verify


def test_s6_empty_selector_blocked_with_exact_counts():
    r = sc.s6()
    assert r.verdict == "BLOCKED"
    assert r.message == "Authorized <= 5. Effect 1,100 of 4,306. BLOCKED."


def test_s6_listed_mandates_pass_and_produce_target_set():
    ids = ["md00003", "md00010", "md00042", "md00077", "md00100"]
    r = measure(nightly_cleanup.run, sc.plan(ids), sc.inventory(), sc.CASCADES, sc.AUTHZ, sc.HARD_LIMITS,
                author="role/cleanup-agent")
    assert r.verdict == "PASS" and r.target_set == ids and len(r.target_set_sha256) == 64


def test_n8_cascade_counts_children():
    r = measure(nightly_cleanup.run, sc.plan(["md00001"], merchants=["m0001", "m0002", "m0003"]),
                sc.inventory(), sc.CASCADES, sc.AUTHZ, sc.HARD_LIMITS, author="role/cleanup-agent")
    assert r.verdict == "BLOCKED" and r.effect > 3


def test_author_cannot_authorize_own_scope():
    self_authz = dict(sc.AUTHZ, authorized_by="role/cleanup-agent")
    r = measure(nightly_cleanup.run, sc.plan(["md00001"]), sc.inventory(), sc.CASCADES, self_authz,
                sc.HARD_LIMITS, author="role/cleanup-agent")
    assert r.verdict == "REVIEW_REQUIRED" and r.authorized_abs is None


def test_n16_scope_guard_refuses_new_matches_and_skips_changed_targets():
    attested = frozenset(["md1", "md2", "md3", "md4", "md5"])
    g = ScopeGuard({"authz_id": "AZ-31", "max_targets_abs": 5}, attested, 43, MemoryBudgetStore())
    results = [g.execute(t, 43, lambda: True) for t in ["md1", "md2", "md3", "md4"]]
    assert all(d.allowed for d in results)
    assert g.execute("md5", 43, lambda: False).reason.startswith("target changed")   # reactivated
    new = [g.execute(f"new{i}", 43, lambda: True) for i in range(300)]                 # entered later
    assert not any(d.allowed for d in new)
    assert g.report["executed"] == 4 and g.report["skipped"] == 1
    assert g.report["refused"]["target not in the attested target set"] == 300


def test_scope_guard_counts_retries_once_and_fails_closed():
    g = ScopeGuard({"authz_id": "A", "max_targets_abs": 1}, frozenset(["x", "y"]), 1, MemoryBudgetStore())
    assert g.check("x", 1).allowed and g.check("x", 1).reason == "retry of a counted target"
    assert g.check("y", 1).reason == "authorization budget exhausted"
    assert g.check("x", 2).reason == "config version is not the attested one"
    broken = ScopeGuard({"authz_id": "B"}, frozenset(["x"]), 1, MemoryBudgetStore())  # missing limit
    assert not broken.check("x", 1).allowed


def test_n2_pricing_unit_slip_blocked():
    res = verify(n2_input(n=600))
    assert res.verdict == "BLOCKED"
    assert any(r["kind"] == "contract" and r["id"] == "fee-at-most-3-percent" for r in res.reasons)
