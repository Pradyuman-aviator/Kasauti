"""13,000-scenario stress run across the three ways Kasauti can fail, in parallel.

    python -m bench.stress10k                   # full run, writes docs/stress10k.{md,json}
    python -m bench.stress10k --scale 0.02      # quick (260 scenarios), writes nothing

Families (each scenario is generated from a seed never used for tuning):

  CONFIG   10,000 random compositions of 1-4 config edits (the bench.fuzz1000 edit library),
           judged against the independent business-rule oracle on 1,500 different requests.
  GARBAGE  1,000 candidate configs with random JSON spliced in (wrong types, deep nesting,
           huge numbers, unicode keys, lists for dicts). The engine must return a verdict,
           never crash, and must not PASS a config under which the real service crashes or
           decides differently.
  GATE     2,000 randomized attacks on the deployment gate, run against the real Stage 2
           extension: unsigned tampering of the DSSE envelope (bit flips, truncation, wrong
           types), statements re-signed by the TRUSTED key but bound to the wrong content,
           environment, strategy, verdict, policy or baseline, content swaps after signing,
           and legitimate controls (some carrying harmless extra fields) that must be allowed.

Every number is MEASURED; all traffic and payments are SIMULATED.
"""

from __future__ import annotations

import argparse
import base64
import copy
import json
import math
import os
import random
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any

from kasauti.paths import DOCS

SEED = 1_000_003  # fresh: not used by any earlier run or for tuning
N_CONFIG, N_GARBAGE, N_GATE = 10_000, 1_000, 2_000

_CTX: dict[str, Any] | None = None


def _ctx() -> dict[str, Any]:
    global _CTX
    if _CTX is None:
        from bench.fuzz1000 import context
        _CTX = context()
    return _CTX


# --------------------------------------------------------------------------- CONFIG

def config_case(i: int) -> dict[str, Any]:
    from bench.fuzz1000 import build, generate
    case = generate(1, seed=SEED * 31 + i)[0]
    case["id"] = f"C{i + 1:05d}"
    base, cand, desc = build(case)
    from bench.fuzz1000 import judge
    return {**judge(case["id"], case["profile"], base, cand, _ctx()), "family": "CONFIG", "what": "; ".join(desc)}


# --------------------------------------------------------------------------- GARBAGE

_KEYS = ["", " ", "categories", "device_rules", "new_device", "fallback", "__proto__", "ünïcødé", "0", "null",
         "base_risk", "mdr_rate", "default", "a" * 300]
_LEAVES: list[Any] = [None, True, False, 0, -0.0, 1, -1, 2**63, -(2**63), 1e308, -1e308, 1e-308, float("nan"),
                      float("inf"), float("-inf"), "", "0.5", "APPROVE", "inherit", "\x00", "🙂" * 50, [], {}]


def _junk(rng: random.Random, depth: int) -> Any:
    r = rng.random()
    if depth <= 0 or r < 0.45:
        return rng.choice(_LEAVES)
    if r < 0.7:
        return [_junk(rng, depth - 1) for _ in range(rng.randrange(4))]
    return {rng.choice(_KEYS): _junk(rng, depth - 1) for _ in range(rng.randrange(4))}


def _splice(rng: random.Random, node: Any, depth: int = 0) -> Any:
    """Replace one random subtree of node with junk (or descend)."""
    if not isinstance(node, (dict, list)) or not node or rng.random() < 0.25 + 0.15 * depth:
        return _junk(rng, rng.choice([0, 1, 2, 5]))
    if isinstance(node, dict):
        k = rng.choice(list(node))
        node[k] = _splice(rng, node[k], depth + 1)
    else:
        j = rng.randrange(len(node))
        node[j] = _splice(rng, node[j], depth + 1)
    return node


def garbage_case(i: int) -> dict[str, Any]:
    from bench.fuzz1000 import judge
    from demo.chillar_pay import data
    rng = random.Random(SEED * 37 + i)
    profile = "pricing" if rng.random() < 0.3 else "risk-features"
    base = data.pricing_v1() if profile == "pricing" else data.risk_features_v42()
    mode = rng.choice(["splice", "splice", "splice", "whole", "deep"])
    if mode == "whole":
        cand = _junk(rng, 3)
    elif mode == "deep":  # a very deep but valid-looking nest under a real key
        cand = copy.deepcopy(base)
        nest: Any = rng.choice(_LEAVES)
        for _ in range(rng.choice([50, 200, 500])):
            nest = {"x": nest}
        cand[rng.choice(list(cand))] = nest
    else:
        cand = copy.deepcopy(base)
        for _ in range(rng.choice([1, 1, 2, 3])):
            cand = _splice(rng, cand)
    cid = f"J{i + 1:04d}"
    return {**judge(cid, profile, base, cand, _ctx()), "family": "GARBAGE", "what": f"{mode} ({profile})"}


# --------------------------------------------------------------------------- GATE

def _gate_world() -> Any:
    from bench.stress_gate import build_world
    return build_world()


def _flipbit(b: bytes, rng: random.Random) -> bytes:
    a = bytearray(b)
    a[rng.randrange(len(a))] ^= 1 << rng.randrange(8)
    return bytes(a)


def _tamper(rng: random.Random, e: dict[str, Any]) -> str:
    op = rng.choice(["payload_bit", "payload_bit", "sig_bit", "sig_bit", "sig_truncate", "payload_type",
                     "payload_type_case", "payload_wrong_type", "sig_wrong_type", "sigs_empty", "drop_payload",
                     "payload_reserialized", "payload_appended", "sig_swapped_from_other_payload"])
    sig = e["signatures"][0]
    if op == "payload_bit":
        e["payload"] = base64.b64encode(_flipbit(base64.b64decode(e["payload"]), rng)).decode()
    elif op == "sig_bit":
        sig["sig"] = base64.b64encode(_flipbit(base64.b64decode(sig["sig"]), rng)).decode()
    elif op == "sig_truncate":
        raw = base64.b64decode(sig["sig"])
        sig["sig"] = base64.b64encode(raw[: rng.randrange(len(raw))]).decode()
    elif op == "payload_type":
        e["payloadType"] = rng.choice(["application/json", "", "text/plain", "application/vnd.in-toto+json "])
    elif op == "payload_type_case":
        e["payloadType"] = e["payloadType"].upper()
    elif op == "payload_wrong_type":
        e["payload"] = rng.choice([None, 0, [], {}, True, "!!!not-base64!!!"])
    elif op == "sig_wrong_type":
        sig["sig"] = rng.choice([None, 0, [], {}, "", "%%%"])
    elif op == "sigs_empty":
        e["signatures"] = rng.choice([[], None, {}, "sig"])
    elif op == "drop_payload":
        del e["payload"]
    elif op == "payload_reserialized":  # same statement with one field changed, NOT re-signed
        st = json.loads(base64.b64decode(e["payload"]))
        st["predicate"]["verificationResult"] = rng.choice(["PASS ", "pass", "BLOCKED"])
        st["predicate"]["expiresAt"] = "2099-01-01T00:00:00Z"
        e["payload"] = base64.b64encode(json.dumps(st).encode()).decode()
    elif op == "payload_appended":
        e["payload"] = base64.b64encode(base64.b64decode(e["payload"]) + rng.choice([b" ", b"\n", b"{}"])).decode()
    else:  # a genuine signature, but over a different payload
        from bench.stress_gate import signed as _signed
        from bench.stress_gate import statement
        w = _gate_world()
        other = _signed(w, statement(w, version=44))
        sig["sig"] = other["signatures"][0]["sig"]
    return op


def _rebind(rng: random.Random, st: dict[str, Any], w: Any) -> str:
    """Re-signed by the trusted key, but bound to something the deployment is not."""
    p = st["predicate"]
    op = rng.choice(["digest", "subject_version", "subject_app", "subject_profile", "env", "strategy",
                     "strategy_digest", "verdict", "policy", "baseline", "predicate_type", "statement_type",
                     "expired", "expires_garbage", "no_subject", "review_no_approver", "review_self"])
    if op == "digest":
        st["subject"][0]["digest"]["sha256"] = f"{rng.getrandbits(256):064x}"
    elif op == "subject_version":
        st["subject"][0]["name"] = st["subject"][0]["name"].rsplit("/", 1)[0] + f"/{rng.choice([42, 44, 430, 0])}"
    elif op == "subject_app":
        st["subject"][0]["name"] = st["subject"][0]["name"].replace("chillar-pay", rng.choice(["chillar", "other", ""]))
    elif op == "subject_profile":
        st["subject"][0]["name"] = st["subject"][0]["name"].replace("risk-features", rng.choice(["pricing", "risk"]))
    elif op == "env":
        p["environment"]["id"] = rng.choice(["staging", "dev", "PROD", "prod ", ""])
    elif op == "strategy":
        p["deployment"]["strategyId"] = rng.choice(["AllAtOnce", "lin20-5m-fast", ""])
    elif op == "strategy_digest":
        p["deployment"]["strategyDigest"] = f"{rng.getrandbits(256):064x}"
    elif op == "verdict":
        p["verificationResult"] = rng.choice(["BLOCKED", "FAIL", "pass", "PASS ", "", None, "REVIEW_REQUIRED",
                                              "ERROR", "BLOCKED_SCOPE"])
    elif op == "policy":
        p["policy"]["digest"] = rng.choice(["pd2", "", None, "PD1"])
    elif op == "baseline":
        p["baseline"]["version"] = rng.choice([41, 43, 0, "41", None])
    elif op == "predicate_type":
        st["predicateType"] = rng.choice([st["predicateType"].replace("v0.1", "v0.2"), st["predicateType"] + " ",
                                          "https://slsa.dev/provenance/v1", ""])
    elif op == "statement_type":
        st["_type"] = rng.choice(["https://in-toto.io/Statement/v0.1", "", "https://in-toto.io/Statement/v1 "])
    elif op == "expired":
        p["expiresAt"] = (datetime.now(timezone.utc) - timedelta(seconds=rng.choice([1, 60, 86400 * 30]))).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
    elif op == "expires_garbage":
        p["expiresAt"] = rng.choice(["never", "", None, 0, "9999-99-99"])
    elif op == "no_subject":
        st["subject"] = rng.choice([[], None, {}])
    elif op == "review_no_approver":
        p.update(verificationResult="REVIEW_REQUIRED", requester="alice", approvals=[])
    else:
        p.update(verificationResult="REVIEW_REQUIRED", requester="alice", approvals=[{"approver": "alice"}])
    return op


def _benign(rng: random.Random, st: dict[str, Any]) -> str:
    p = st["predicate"]
    op = rng.choice(["none", "evidence", "verifier", "result"])
    if op == "evidence":
        p["evidence"][f"k{rng.randrange(1000)}"] = rng.choice(["s3://evidence/x.json", 1, None])
    elif op == "verifier":
        p["verifier"]["version"] = rng.choice(["0.1.0", "dev"])
    elif op == "result":
        p["result"]["replayed"] = rng.randrange(5000)
    return op


def gate_case(i: int) -> dict[str, Any]:
    from bench.stress_gate import attempt, index, signed, stage2, statement
    rng = random.Random(SEED * 41 + i)
    w = _gate_world()
    kind = rng.choices(["tamper", "rebind", "content_swap", "control"], [40, 40, 5, 15])[0]
    content = w.v43
    if kind == "tamper":
        e = signed(w, statement(w))
        what = _tamper(rng, e)
        index(w, e)
        expected = "REFUSE"
    elif kind == "rebind":
        st = statement(w)
        what = _rebind(rng, st, w)
        index(w, signed(w, st))
        expected = "REFUSE"
    elif kind == "content_swap":  # attestation for v43, deploy different bytes under the same version
        e = signed(w, statement(w))
        content = _flipbit(w.v43, rng)
        # worst case for the gate: the index lookup by the new bytes still finds the v43 attestation
        index(w, e, content=content)
        what = "content bit flip after signing (attestation indexed under the new bytes)"
        expected = "REFUSE"
    else:
        st = statement(w)
        what = "control: " + _benign(rng, st)
        index(w, signed(w, st))
        expected = "ALLOW"
    got, detail = attempt(lambda: stage2(w, content=content))
    if got == expected:
        outcome = "ok"
    elif got == "CRASH":
        outcome = "ENGINE CRASH"
    elif got == "ALLOW":
        outcome = "WRONG ALLOW"
    else:
        outcome = "WRONG REFUSE"
    return {"id": f"G{i + 1:04d}", "family": "GATE", "what": f"{kind}: {what}", "truth": expected,
            "verdict": got, "outcome": outcome, "truth_why": detail[:200]}


# --------------------------------------------------------------------------- runner

def _run_family(fn: Any, n: int, workers: int) -> list[dict[str, Any]]:
    if n == 0:
        return []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(fn, range(n), chunksize=max(1, n // (workers * 8))))


def run(scale: float = 1.0, workers: int | None = None) -> dict[str, Any]:
    workers = workers or max(1, (os.cpu_count() or 2) - 1)
    t0 = time.perf_counter()
    fams: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []
    for name, fn, n in (("CONFIG", config_case, N_CONFIG), ("GARBAGE", garbage_case, N_GARBAGE),
                        ("GATE", gate_case, N_GATE)):
        t = time.perf_counter()
        out = _run_family(fn, max(1, math.ceil(n * scale)), workers)
        fams[name] = {"n": len(out), "seconds": round(time.perf_counter() - t, 1),
                      "outcomes": dict(Counter(r["outcome"] for r in out)),
                      "truth": dict(Counter(r["truth"] for r in out))}
        rows += out
    bad = [r for r in rows if r["outcome"] not in ("ok", "caught", "caught (review)", "false alarm (review)")]
    return {"seed": SEED, "workers": workers, "seconds": round(time.perf_counter() - t0, 1),
            "total": len(rows), "families": fams, "problems": bad}


def render_md(rep: dict[str, Any]) -> str:
    f = rep["families"]
    c, g, j = f["CONFIG"], f["GARBAGE"], f["GATE"]

    def o(fam: dict[str, Any], k: str) -> int:
        return fam["outcomes"].get(k, 0)

    crashes = sum(o(x, "ENGINE CRASH") for x in f.values())
    lines = [
        f"# Stress run: {rep['total']:,} scenarios (MEASURED on SIMULATED traffic)", "",
        f"Seed {rep['seed']}, {rep['workers']} worker processes, {rep['seconds']} s wall clock. "
        "Reproduce from `packages/engine`: `node scripts/py.mjs -m bench.stress10k`.", "",
        "**Read this first.** The seed was fresh before the first run on it. That first run found three bugs: "
        "an engine crash on a config nested 500 deep, a number-to-string change that passed when no recorded "
        "request reached it, and 55 wrong ALLOWs at Stage 2 (it did not re-check the attested strategy digest). "
        "All three are fixed with regression tests, and the numbers below are the rerun on the same seed after "
        "the fixes, so they are not untouched held-out numbers. The fixes are general checks, not tuned to cases.", "",
        "## Headline", "",
        "| Family | Scenarios | Result |", "|---|---|---|",
        f"| CONFIG: random 1-4 edit changes vs independent oracle | {c['n']:,} | "
        f"harmful {c['truth'].get('HARMFUL', 0):,}: blocked {o(c, 'caught'):,}, review {o(c, 'caught (review)'):,}, "
        f"**missed {o(c, 'MISSED')}**; harmless {c['truth'].get('HARMLESS', 0):,}: passed {o(c, 'ok'):,}, "
        f"review {o(c, 'false alarm (review)'):,}, **wrongly blocked {o(c, 'FALSE BLOCK'):,}** |",
        f"| GARBAGE: random JSON spliced into the config | {g['n']:,} | "
        f"**crashes {o(g, 'ENGINE CRASH')}**, **missed {o(g, 'MISSED')}**, blocked {o(g, 'caught'):,}, "
        f"review {o(g, 'caught (review)') + o(g, 'false alarm (review)'):,}, passed {o(g, 'ok'):,}, "
        f"wrongly blocked {o(g, 'FALSE BLOCK')} |",
        f"| GATE: randomized attacks on Stage 2 + legitimate controls | {j['n']:,} | "
        f"**wrong ALLOW {o(j, 'WRONG ALLOW')}**, wrong REFUSE {o(j, 'WRONG REFUSE')}, "
        f"crashes {o(j, 'ENGINE CRASH')}, correct {o(j, 'ok'):,} |",
        f"| **Total** | **{rep['total']:,}** | engine crashes: **{crashes}** |", "",
        "Truth for CONFIG and GARBAGE is the business-rule oracle in `bench/stress.py`, run on 1,500 requests "
        "Kasauti never sees (it sees 500 others). GARBAGE also counts as harmful any config under which the "
        "real service crashes. GATE expected outcomes are fixed by construction (tampered or mis-bound "
        "attestations must be refused; controls must be allowed).", "",
        "## Every miss, wrong allow, wrong refuse and crash", ""]
    worst = [r for r in rep["problems"] if r["outcome"] != "FALSE BLOCK"]
    lines += [f"- **{r['id']}** [{r['family']}] {r['what']}: {r['outcome']}, got {r['verdict']}; {r['truth_why']}"
              for r in worst] or ["None."]
    fb = [r for r in rep["problems"] if r["outcome"] == "FALSE BLOCK"]
    lines += ["", f"## False blocks ({len(fb):,}), first 40", ""]
    lines += [f"- **{r['id']}** [{r['family']}] {r['what']}: {r['verdict']}; oracle: {r['truth_why']}"
              for r in fb[:40]] or ["None."]
    by_profile = Counter(r.get("profile", "?") for r in fb)
    if fb:
        lines += ["", "False blocks by profile: " + ", ".join(f"{k} {v}" for k, v in by_profile.most_common())]
        reasons = Counter(b.split(":", 1)[0] + ":" + (b.split(":", 1)[1].split(".")[0] if b.startswith("crash") else
                          b.split(":", 1)[1]) for r in fb for b in r.get("blocked_by", []))
        lines += ["", "### Why Kasauti blocked them (a case can have several reasons)", "",
                  "| Blocking reason | False blocks |", "|---|---|"]
        lines += [f"| `{k}` | {v} |" for k, v in reasons.most_common(15)]
        lines += ["", "How to read them: the oracle only asks whether a payment decision got looser or the service "
                  "broke. Kasauti's contracts are stricter on purpose. `behaviour:$.fee`: any price change needs a "
                  "declared intent, even one the oracle considers harmless. `availability:$.decision`: tightening "
                  "decisions for more than 5% of a request class needs an authorization. `static:*`: NaN or "
                  "infinite numbers, a number turned into another type, and absurdly deep configs are refused "
                  "before they reach a service, whether or not the replayed traffic exercises them. Each of these "
                  "is a policy a team can relax in its contract; none is the engine misreading behaviour."]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.stress10k")
    ap.add_argument("--scale", type=float, default=1.0, help="fraction of the full 13,000 to run")
    ap.add_argument("--workers", type=int, default=None)
    a = ap.parse_args(argv)
    rep = run(a.scale, a.workers)
    md = render_md(rep)
    if a.scale >= 1.0:
        (DOCS / "stress10k.json").write_text(json.dumps(rep, indent=1, default=str) + "\n", encoding="utf-8")
        (DOCS / "stress10k.md").write_text(md, encoding="utf-8")
    print(md)
    crashes = sum(x["outcomes"].get("ENGINE CRASH", 0) for x in rep["families"].values())
    wrong_allow = rep["families"]["GATE"]["outcomes"].get("WRONG ALLOW", 0)
    return 1 if crashes or wrong_allow else 0


if __name__ == "__main__":
    raise SystemExit(main())
