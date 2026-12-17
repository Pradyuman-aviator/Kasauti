"""Scope scenarios (SIMULATED): S6 empty selector, N8 cascade, N9 stale inventory."""

from __future__ import annotations

import json
import random
from typing import Any

from demo.chillar_pay import nightly_cleanup
from kasauti.attest.signer import LocalSigner, sign_statement
from kasauti.attest.statement import build_statement, sha256_hex
from kasauti.attest.verifier import Expected, Refused, check_bindings, load_public_key, verify_signature
from kasauti.scope.effect import Inventory, measure

CASCADES = [{"from": "merchant", "to": "mandate"}]
HARD_LIMITS = {"abs": 50, "pct": 1.0}
AUTHZ = {"authz_id": "AZ-31", "max_targets_abs": 5, "max_targets_pct": 0.5,
         "author_of_change": "role/cleanup-agent", "authorized_by": "role/ops-lead"}


def inventory(seed: int = 20) -> Inventory:
    """4,306 resources: 300 merchants and 4,006 mandates, 1,100 of them in SELECTED."""
    rng = random.Random(seed)
    merchants = [{"id": f"m{i:04d}", "type": "merchant", "status": "ACTIVE"} for i in range(300)]
    mandates = []
    for i in range(4006):
        mandates.append({"id": f"md{i:05d}", "type": "mandate", "status": "SELECTED" if i < 1100 else "ACTIVE",
                         "parent": merchants[rng.randrange(300)]["id"]})
    return Inventory(merchants + mandates)


def plan(pending: list[str] | None = None, merchants: list[str] | None = None) -> dict[str, Any]:
    return {"selected_status": "SELECTED", "pending_delete": pending or [], "delete_merchants": merchants or []}


def s6() -> Any:
    return measure(nightly_cleanup.run, plan([]), inventory(), CASCADES, AUTHZ, HARD_LIMITS,
                   author="role/cleanup-agent")


def run_s6() -> dict[str, Any]:
    ok = measure(nightly_cleanup.run, plan(["md00003", "md00010", "md00042", "md00077", "md00100"]),
                 inventory(), CASCADES, AUTHZ, HARD_LIMITS, author="role/cleanup-agent")
    bad = s6()
    print("\n== S6 cleanup-plan with 5 listed mandates:", ok.message)
    print("== S6 cleanup-plan with an EMPTY pending_delete (Cloudflare Feb 2026 shape):", bad.message)
    return {"ok": ok.to_json() | {"target_set": ok.target_set}, "bad": bad.to_json() | {"target_set": bad.target_set[:5]}}


# --------------------------------------------------------------------------- N9

N9_INITIAL_SELECTED = 4
N9_NEWLY_SELECTED = 500


def n9_inventory(newly_selected: int = 0) -> Inventory:
    """The S6 inventory with only 4 mandates in SELECTED; ``newly_selected`` more enter it later."""
    inv = inventory()
    for m in inv.by_type("mandate"):
        i = int(m["id"][2:])
        m["status"] = "SELECTED" if i < N9_INITIAL_SELECTED + newly_selected else "ACTIVE"
    return inv


def run_n9() -> dict[str, Any]:
    """Stale inventory: attested at one inventory epoch, deployed at another (§7.8, Stage 2 check 6).

    The plan selects by state (`pending_delete` empty: every mandate in SELECTED),
    so its effect depends on the inventory, not only on the config.
    """
    cfg = plan([])
    content = json.dumps(cfg, sort_keys=True).encode()
    before = n9_inventory()
    first = measure(nightly_cleanup.run, cfg, before, CASCADES, AUTHZ, HARD_LIMITS, author="role/cleanup-agent")
    signer = LocalSigner()
    st = build_statement(
        app="chillar-pay", profile="cleanup-plan", version=7, content=content,
        environment={"id": "prod", "name": "prod"}, purpose="deploy", baseline={"version": 6},
        policy={"id": "pol_88", "digest": "pd1"}, verdict=first.verdict,
        deployment={"strategyId": "AllAtOnce"},
        extra={"inventory": {"epoch": first.inventory_digest, "targetSetSha256": first.target_set_sha256,
                             "effect": first.effect}})
    envelope = sign_statement(st, signer)
    key = load_public_key(signer.public_key_der())

    def stage2(epoch: str) -> str:
        exp = Expected(app="chillar-pay", profile="cleanup-plan", version=7, content_sha256=sha256_hex(content),
                       env_id="prod", env_name="prod", policy_digest="pd1", baseline_version=6,
                       inventory_epoch=epoch)
        try:
            check_bindings(verify_signature(envelope, key), exp)
        except Refused as exc:
            return f"REFUSED (check {exc.check}): {exc.reason}"
        return "ALLOWED"

    after = n9_inventory(N9_NEWLY_SELECTED)
    same = stage2(before.digest())
    stale = stage2(after.digest())
    second = measure(nightly_cleanup.run, cfg, after, CASCADES, AUTHZ, HARD_LIMITS, author="role/cleanup-agent")
    print("\n== N9 stale inventory (SIMULATED inventory): cleanup-plan v7 selects every mandate in SELECTED")
    print(f"  verify at epoch {before.digest()[:12]}: {first.message} Attested with the inventory epoch.")
    print(f"  Stage 2, inventory unchanged:                      {same}")
    print(f"  {N9_NEWLY_SELECTED} mandates enter SELECTED; epoch is now {after.digest()[:12]}")
    print(f"  Stage 2, inventory changed since verification:     {stale}")
    print(f"  re-verify at the new epoch: {second.message}")
    return {"first": first.to_json() | {"target_set": first.target_set},
            "stage2_unchanged": same, "stage2_stale": stale,
            "reverify": second.to_json() | {"target_set": second.target_set[:5]},
            "label": "SIMULATED inventory; MEASURED effect"}
