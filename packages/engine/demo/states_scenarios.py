"""N24: 'deployed' is not 'in use'. The four-state reconciler (§7.10). SIMULATED.

chillar-pay's derived velocity table is a profile whose consumer (score_payment)
caches it in memory and declares a 30-minute cache TTL. v43 is verified, attested
and deployed through the broker. Three runs of the reconciler, each reading the
states the way the scheduled Lambda does (intents, attestations, AppConfig
deployments, served-version telemetry), from in-memory stand-ins:

1. stale cache: the cache resets its timer on every read (sliding expiry), so under
   steady traffic it never reloads. After the grace period (2 x 45 s + 1800 s) v43 is
   deployed but v42 is still served -> ALERT, v43 is not LPG-eligible.
2. control: the cache reloads at its TTL. After the grace period v43 is served on
   100% of requests in every class -> no mismatch, LPG-eligible.
3. gate incident: someone starts a deployment of v66 without going through the
   broker; it completes, and no attestation exists -> GATE INCIDENT alert.

All traffic, timings and deployments are SIMULATED.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from kasauti.attest.signer import LocalSigner, sign_statement
from kasauti.attest.statement import build_statement
from kasauti.attest.verifier import load_public_key
from kasauti.reconcile.aws_reader import AwsStateReader, Target, run_reconcile, served_item
from kasauti.reconcile.memory import MemoryAppConfigClient, MemoryTable
from kasauti.reconcile.states import ServedRecord, grace_period_s

APP, ENV, PROFILE = "chillar-pay", "prod", "velocity-table"
CACHE_TTL_S = 1800
POLL_S = 45
T0 = 1_766_000_000.0          # v43 deployment completes (SIMULATED clock)
WINDOW_S = 300                # telemetry window
CLASSES = ["UPI", "CARD"]
LABEL = "SIMULATED"


def _content(version: int) -> bytes:
    return json.dumps({"version": version, "velocity": {"UPI": 12 + version % 2, "CARD": 6}}, sort_keys=True).encode()


def _attest(table: MemoryTable, signer: LocalSigner, version: int, issued: str) -> None:
    content = _content(version)
    st = build_statement(app=APP, profile=PROFILE, version=version, content=content,
                         environment={"id": ENV, "name": ENV}, purpose="deploy", baseline={"version": version - 1},
                         policy={"id": "velocity", "digest": "pd1"}, verdict="PASS",
                         deployment={"strategyId": "lin20-5m", "strategyDigest": "sd1"})
    sha = hashlib.sha256(content).hexdigest()
    table.put_item(Item={"pk": f"ATTSUBJ#{APP}#{ENV}#{PROFILE}#{sha}", "sk": issued,
                         "attestation_id": f"att_v{version}", "envelope": json.dumps(sign_statement(st, signer).to_json())})


def _telemetry(table: MemoryTable, refresh_at: float | None, until: float) -> None:
    """score_payment reports which version served each request class, per 5-minute window.

    Before ``refresh_at`` its cache holds v42; after it, v43. ``None`` = never refreshes.
    """
    end = T0 + WINDOW_S
    while end <= until:
        for klass, n in (("UPI", 700), ("CARD", 300)):
            version = 43 if refresh_at is not None and end - WINDOW_S >= refresh_at else 42
            rec = ServedRecord("score_payment", "17", PROFILE, version, n, end, klass)
            table.put_item(Item=served_item(APP, ENV, rec))
        end += WINDOW_S


def world(refresh_at: float | None, now: float) -> tuple[MemoryTable, MemoryAppConfigClient, LocalSigner]:
    table, ac, signer = MemoryTable(), MemoryAppConfigClient(), LocalSigner()
    _attest(table, signer, 42, "2025-12-16T10:00:00Z")
    _attest(table, signer, 43, "2025-12-17T18:00:00Z")
    table.put_item(Item={"pk": f"DEPINTENT#{APP}#{ENV}#{PROFILE}", "sk": "int_v43", "version": "43",
                         "requested_at": T0 - 600, "consumed": True})
    ac.complete(APP, ENV, PROFILE, 42, T0 - 86_400)
    ac.complete(APP, ENV, PROFILE, 43, T0)
    _telemetry(table, refresh_at, now)
    return table, ac, signer


def _run(title: str, table: MemoryTable, ac: MemoryAppConfigClient, signer: LocalSigner, now: float) -> dict[str, Any]:
    reader = AwsStateReader(table, ac, load_public_key(signer.public_key_der()))
    target = Target(APP, ENV, PROFILE, cache_ttl_s=CACHE_TTL_S, poll_interval_s=POLL_S, classes=CLASSES)
    alerts: list[tuple[str, str]] = []
    out = run_reconcile([target], reader, now=now, publish=lambda s, m: alerts.append((s, m)))
    r = out["results"][0]
    s = r["states"]
    print(f"\n== N24 {title} ({LABEL}) at deploy+{now - T0:.0f} s, grace {grace_period_s(POLL_S, CACHE_TTL_S):.0f} s")
    print(f"  desired v{s['desired']} | validated {', '.join('v' + v for v in s['validated'])} | "
          f"deployed v{s['deployed']} | served {', '.join('v' + v for v in s['served'])}")
    for m in r["mismatches"]:
        print(f"  [{m['severity'].upper()}] {m['kind']}: {m['message']}")
    if not r["mismatches"]:
        print("  OK: all four states agree")
    print(f"  LPG-eligible: {'yes' if r['lpg_eligible'] else 'no'}")
    return {**r, "published": alerts, "label": LABEL}


def stale_cache() -> dict[str, Any]:
    now = T0 + 2100
    return _run("stale cache: deployed v43, served v42", *world(None, now), now)


def control() -> dict[str, Any]:
    now = T0 + 2100
    return _run("control: cache reloads at its TTL", *world(T0 + CACHE_TTL_S, now), now)


def gate_incident() -> dict[str, Any]:
    now = T0 + 7200
    table, ac, signer = world(T0 + CACHE_TTL_S, now)
    ac.complete(APP, ENV, PROFILE, 66, T0 + 6000)      # StartDeployment outside the broker; no attestation
    return _run("gate incident: v66 deployed without attestation", table, ac, signer, now)


def run_n24() -> dict[str, Any]:
    out: dict[str, Any] = {"stale_cache": stale_cache(), "control": control(), "gate_incident": gate_incident()}

    def verdict(r: dict[str, Any]) -> str:
        kinds = sorted({m["kind"] for m in r["mismatches"] if m["severity"] == "alert"})
        return f"{'ALERT ' + ', '.join(kinds) if kinds else 'OK'}; LPG-eligible {'yes' if r['lpg_eligible'] else 'no'}"
    print(f"\nN24 ({LABEL}): " + " | ".join(f"{k}: {verdict(r)}" for k, r in out.items()))
    out["label"] = LABEL
    return out
