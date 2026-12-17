"""Held-out evaluation (§14.4, issue #32).

Protocol:
  1. Sat 19 Dec 12:00 IST: `python -m bench.heldout_run freeze` hashes every file
     that decides a verdict (engine, comparators, contracts, demo services) into
     bench/heldout/FREEZE.json. Commit it. Rules do not change after this.
  2. After the freeze, people who did not write the rules add cases to
     bench/heldout/cases/*.yaml (copy _template.yaml). Each case states its
     expected verdict BEFORE it is run.
  3. `python -m bench.heldout_run` replays every case, compares Kasauti's verdict
     to the author's label and writes docs/heldout.{md,json}. Misses are listed
     first. If any frozen file changed, or a case was written before the freeze,
     the report says so at the top: those results are not held-out.

Every number in the report is MEASURED on the local replay of 2,000 requests.
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

from demo.chillar_pay import data, price_quote, score_payment
from kasauti.compare.contract import Contract
from kasauti.paths import DOCS
from kasauti.verify.engine import VerifyInput, verify

ROOT = Path(__file__).resolve().parent.parent
HELDOUT = ROOT / "bench" / "heldout"
CASES = HELDOUT / "cases"
FREEZE = HELDOUT / "FREEZE.json"
CONTRACTS = ROOT / "demo" / "chillar_pay" / "contracts"
FROZEN_GLOBS = [
    "kasauti/compare/*.py", "kasauti/verify/*.py", "kasauti/diff/*.py",
    "demo/chillar_pay/contracts/*.yaml", "demo/chillar_pay/score_payment.py",
    "demo/chillar_pay/price_quote.py", "demo/chillar_pay/data.py",
]
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
BLOCKING = {"BLOCKED", "INCONCLUSIVE"}

PROFILES: dict[str, dict[str, Any]] = {
    "risk-features": {"handler": score_payment.handler, "base": data.risk_features_v42,
                      "contract": "risk-features.yaml", "version": 42},
    "pricing": {"handler": price_quote.handler, "base": data.pricing_v1,
                "contract": "pricing.yaml", "version": 1},
}


# --------------------------------------------------------------------------- freeze

def rule_hashes(root: Path = ROOT) -> dict[str, str]:
    out = {}
    for pattern in FROZEN_GLOBS:
        for p in sorted(root.glob(pattern)):
            out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    return out


def freeze(path: Path = FREEZE, now: dt.datetime | None = None) -> dict[str, Any]:
    rec = {"frozen_at": (now or dt.datetime.now(IST)).isoformat(timespec="seconds"), "files": rule_hashes()}
    path.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    return rec


def freeze_status(path: Path = FREEZE) -> tuple[dt.datetime | None, list[str]]:
    """(freeze time, files changed since the freeze). No freeze file: (None, [])."""
    if not path.exists():
        return None, []
    rec = json.loads(path.read_text(encoding="utf-8"))
    now = rule_hashes()
    changed = sorted(f for f in set(rec["files"]) | set(now) if rec["files"].get(f) != now.get(f))
    return dt.datetime.fromisoformat(rec["frozen_at"]), changed


# --------------------------------------------------------------------------- cases

def _walk(cfg: Any, path: str) -> tuple[Any, str]:
    parts = path.split(".")
    node = cfg
    for p in parts[:-1]:
        node = node[int(p)] if isinstance(node, list) else node[p]
    return node, parts[-1]


def apply_edits(base: dict[str, Any], edits: list[dict[str, Any]]) -> dict[str, Any]:
    cfg = copy.deepcopy(base)
    for e in edits:
        node, key = _walk(cfg, e["path"])
        k: Any = int(key) if isinstance(node, list) else key
        if e.get("delete"):
            del node[k]
        elif "scale" in e:
            node[k] = node[k] * e["scale"]
        else:
            node[k] = e["set"]
    return cfg


def load_cases(folder: Path = CASES) -> list[dict[str, Any]]:
    cases = []
    for p in sorted(folder.glob("*.yaml")):
        if p.name.startswith("_"):
            continue
        c = yaml.safe_load(p.read_text(encoding="utf-8"))
        c["file"] = p.name
        missing = [k for k in ("id", "profile", "edits", "expected", "author", "written_at") if k not in c]
        if missing:
            raise ValueError(f"{p.name}: missing {missing}")
        if c["expected"] not in ("BLOCK", "PASS"):
            raise ValueError(f"{p.name}: expected must be BLOCK or PASS")
        if c["profile"] not in PROFILES:
            raise ValueError(f"{p.name}: profile must be one of {sorted(PROFILES)}")
        cases.append(c)
    return cases


def run_case(case: dict[str, Any], n: int = 2000) -> dict[str, Any]:
    prof = PROFILES[case["profile"]]
    base = prof["base"]()
    cand = apply_edits(base, case["edits"])
    res = verify(VerifyInput(
        handler=prof["handler"], profile=case["profile"], baseline=base, candidate=cand,
        corpus=data.traffic(n), contract=Contract.load(CONTRACTS / prof["contract"]),
        change_request=case.get("change_request"), request_class=data.request_class,
        baseline_version=prof["version"], candidate_version=f"heldout-{case['id']}",
    ))
    got = "BLOCK" if res.verdict in BLOCKING else "PASS"
    return {"id": case["id"], "file": case["file"], "author": case["author"],
            "written_at": str(case["written_at"]), "v04_mechanism": case.get("v04_mechanism") or "",
            "expected": case["expected"], "verdict": res.verdict, "got": got,
            "hit": got == case["expected"], "why": case.get("why", ""),
            "reasons": [r.get("why") or r.get("id") or r.get("kind") for r in res.reasons][:3]}


def _written_at(c: dict[str, Any]) -> dt.datetime:
    w = c["written_at"]
    t = w if isinstance(w, dt.datetime) else dt.datetime.fromisoformat(str(w))
    return t if t.tzinfo else t.replace(tzinfo=IST)


def evaluate(cases: list[dict[str, Any]], n: int = 2000, freeze_path: Path = FREEZE) -> dict[str, Any]:
    frozen_at, changed = freeze_status(freeze_path)
    early = [c["id"] for c in cases if frozen_at and _written_at(c) < frozen_at]
    rows = [run_case(c, n) for c in cases]
    tp = sum(r["expected"] == "BLOCK" and r["got"] == "BLOCK" for r in rows)
    fn = sum(r["expected"] == "BLOCK" and r["got"] == "PASS" for r in rows)
    fp = sum(r["expected"] == "PASS" and r["got"] == "BLOCK" for r in rows)
    tn = sum(r["expected"] == "PASS" and r["got"] == "PASS" for r in rows)
    warnings = []
    if frozen_at is None:
        warnings.append("No FREEZE.json: rules were never frozen, so these are NOT held-out results.")
    if changed:
        warnings.append(f"Rules changed after the freeze ({len(changed)} files): {', '.join(changed)}")
    if early:
        warnings.append(f"Cases written before the freeze (not held-out): {', '.join(early)}")
    return {"frozen_at": frozen_at.isoformat() if frozen_at else None, "warnings": warnings,
            "n_requests": n, "cases": rows,
            "summary": {"cases": len(rows), "hits": tp + tn, "harmful_blocked": tp, "harmful_missed": fn,
                        "harmless_blocked": fp, "harmless_passed": tn,
                        "external_authors": len({r["author"] for r in rows}),
                        "v04_cases": sum(bool(r["v04_mechanism"]) for r in rows)}}


def render_md(rep: dict[str, Any]) -> str:
    s = rep["summary"]
    out = ["# Held-out results (MEASURED)", ""]
    for w in rep["warnings"]:
        out.append(f"> **Warning:** {w}")
    if rep["warnings"]:
        out.append("")
    out += [f"Rules frozen at: {rep['frozen_at'] or 'never'}. Each case replays {rep['n_requests']:,} recorded requests.", "",
            f"- Cases: {s['cases']} ({s['v04_cases']} use a v0.4 mechanism), authors: {s['external_authors']}",
            f"- Harmful changes blocked: {s['harmful_blocked']} of {s['harmful_blocked'] + s['harmful_missed']}",
            f"- Harmless changes blocked (false alarms): {s['harmless_blocked']} of {s['harmless_blocked'] + s['harmless_passed']}",
            "", "## Misses first", ""]
    misses = [r for r in rep["cases"] if not r["hit"]]
    out += [f"- **{r['id']}** ({r['author']}): expected {r['expected']}, got {r['verdict']}. {r['why']}" for r in misses] or ["None."]
    out += ["", "## All cases", "", "| Case | Author | Mechanism | Expected | Kasauti | Hit |", "|---|---|---|---|---|---|"]
    out += [f"| {r['id']} | {r['author']} | {r['v04_mechanism'] or '-'} | {r['expected']} | {r['verdict']} | {'yes' if r['hit'] else '**no**'} |"
            for r in rep["cases"]]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m bench.heldout_run")
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "freeze"])
    ap.add_argument("-n", type=int, default=2000)
    a = ap.parse_args(argv)
    if a.cmd == "freeze":
        rec = freeze()
        print(f"Frozen {len(rec['files'])} files at {rec['frozen_at']} -> {FREEZE.relative_to(ROOT)}. Commit it.")
        return 0
    cases = load_cases()
    if not cases:
        print("No cases in bench/heldout/cases/ (copy _template.yaml).")
        return 1
    rep = evaluate(cases, a.n)
    (DOCS / "heldout.json").write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    (DOCS / "heldout.md").write_text(render_md(rep), encoding="utf-8")
    print(render_md(rep))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
