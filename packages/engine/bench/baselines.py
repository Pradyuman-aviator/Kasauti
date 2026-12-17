"""Baselines B3 (historical invariants) and B5 (alarm-based rollback), plus the per-request oracle.

B3 mines simple per-path rules from a history of benign config versions and
blocks a candidate that breaks any of them. No replay.

B5 is not a pre-deploy gate: it simulates a linear 20%/min rollout over the
held traffic with an error-rate alarm (crashes only, 2% over a one-minute
window) and counts how many SIMULATED wrong decisions reach users before the
alarm stops the rollout. A wrong decision is an HTTP-200 response that breaks
a contract invariant; the alarm cannot see those.
"""

from __future__ import annotations

import dataclasses
import json
import random
from typing import Any

from demo.scenarios_local import n1_input
from kasauti.verify.local_replay import run_one, snapshot

# --------------------------------------------------------------------------- per-request oracle


class Oracle:
    """Per-request ground truth on a traffic set: (crash, wrong decision) for each request.

    Same logic as the verdict engine with noise runs off and a cached baseline: a
    crash is a candidate exception where the baseline had none; a wrong decision is
    a response that breaks a contract invariant the baseline response kept. Results
    are cached by config content, since many mutations repeat across seeds.
    """

    def __init__(self, traffic: list[dict[str, Any]]):
        inp = dataclasses.replace(n1_input(n=0), corpus=traffic, change_request=None, noise_runs=False)
        self.handler, self.profile, self.contract = inp.handler, inp.profile, inp.contract
        self.traffic = traffic
        self.baseline_cfg = inp.baseline
        snap = snapshot(inp.profile, inp.baseline, inp.baseline_version)
        self.base = [run_one(inp.handler, r, snap) for r in traffic]
        self.base_holds = [
            [inv.holds(self.contract.context(r, b.body, inp.baseline)) for inv in self.contract.invariants]
            if not b.exception else None
            for r, b in zip(traffic, self.base, strict=True)
        ]
        self._cache: dict[str, list[tuple[bool, bool]]] = {}
        self.evaluations = 0

    def flags(self, cfg: dict[str, Any]) -> list[tuple[bool, bool]]:
        key = json.dumps(cfg, sort_keys=True)
        if key in self._cache:
            return self._cache[key]
        self.evaluations += 1
        snap = snapshot(self.profile, cfg, "candidate")
        out = []
        for r, b, holds in zip(self.traffic, self.base, self.base_holds, strict=True):
            c = run_one(self.handler, r, snap)
            if c.exception and not b.exception:
                out.append((True, False))
                continue
            if c.exception or holds is None:
                out.append((False, False))
                continue
            ctx = self.contract.context(r, c.body, cfg)
            wrong = any(h and not inv.holds(ctx) for inv, h in zip(self.contract.invariants, holds, strict=True))
            out.append((False, wrong))
        self._cache[key] = out
        return out

    def harmful(self, cfg: dict[str, Any]) -> bool:
        return any(crash or wrong for crash, wrong in self.flags(cfg))


# --------------------------------------------------------------------------- B3 historical invariants

def _leaves(obj: Any, prefix: tuple[str, ...] = ()) -> dict[tuple[str, ...], Any]:
    if isinstance(obj, dict) and obj:
        out: dict[tuple[str, ...], Any] = {}
        for k, v in obj.items():
            out.update(_leaves(v, (*prefix, str(k))))
        return out
    return {prefix: obj}


def _kind(v: Any) -> str:
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "number"
    return type(v).__name__


@dataclasses.dataclass
class PathRule:
    path: tuple[str, ...]
    kind: str
    low: float | None = None
    high: float | None = None
    enum: frozenset[Any] | None = None
    non_empty: bool = False

    def broken(self, value: Any) -> str | None:
        if _kind(value) != self.kind:
            return "type"
        if self.low is not None and self.high is not None and not self.low <= value <= self.high:
            return "band"
        if self.enum is not None and value not in self.enum:
            return "enum"
        if self.non_empty and not value:
            return "empty"
        return None


def mine_rules(history: list[dict[str, Any]], margin: float = 0.1, max_enum: int = 5) -> list[PathRule]:
    """One rule per path present in every historical version.

    Numbers get a min/max band widened by `margin` of the largest magnitude seen;
    strings with at most `max_enum` distinct values get an enum set; values that
    were never empty must stay non-empty; the path itself must stay present.
    """
    flat = [_leaves(v) for v in history]
    common = set(flat[0]).intersection(*flat[1:])
    rules = []
    for path in sorted(common):
        values = [f[path] for f in flat]
        kinds = {_kind(v) for v in values}
        if len(kinds) != 1:
            continue
        kind = kinds.pop()
        rule = PathRule(path, kind)
        if kind == "number":
            lo, hi = min(values), max(values)
            pad = margin * max(abs(lo), abs(hi))
            rule.low, rule.high = lo - pad, hi + pad
        elif kind in ("str", "bool"):
            distinct = {v for v in values}
            if len(distinct) <= max_enum:
                rule.enum = frozenset(distinct)
        if kind in ("str", "list", "dict"):
            rule.non_empty = all(values)
        rules.append(rule)
    return rules


def b3_violations(rules: list[PathRule], cfg: dict[str, Any]) -> list[str]:
    flat = _leaves(cfg)
    out = []
    for rule in rules:
        if rule.path not in flat:
            out.append(f"{'.'.join(rule.path)}: missing")
            continue
        why = rule.broken(flat[rule.path])
        if why:
            out.append(f"{'.'.join(rule.path)}: {why}")
    return out


def history(base: dict[str, Any], n: int = 8, seed: int = 3131) -> list[dict[str, Any]]:
    """The base version plus `n` benign refreshes from the benign generator (fixed seed)."""
    from bench.harness import benign_mutations
    return [base] + [cfg for _, cfg in benign_mutations(random.Random(seed), base, n)]


def make_b3(base: dict[str, Any]):
    rules = mine_rules(history(base))

    def gate(cfg: dict[str, Any]) -> bool:
        return bool(b3_violations(rules, cfg))

    gate.rules = rules  # type: ignore[attr-defined]
    return gate


# --------------------------------------------------------------------------- B5 alarm-based rollback

ROLLOUT_MINUTES = 10          # held traffic is spread evenly over 10 minutes
STEP_PER_MINUTE = 0.2         # linear 20%/min: 20%, 40%, ... 100% from minute 5
ALARM_THRESHOLD = 0.02        # error rate over a one-minute window
ROUTING_SEED = 2020


def rollout(flags: list[tuple[bool, bool]], *, alarm: bool = True) -> dict[str, Any]:
    """Simulate a linear rollout over the held traffic.

    flags[i] = (crash, wrong decision) if request i is served by the candidate.
    The alarm sees errors (crashes) only, over all invocations in each minute,
    and fires at the end of the first minute whose error rate exceeds 2%. After
    it fires, traffic goes back to the baseline.
    """
    n = len(flags)
    rng = random.Random(ROUTING_SEED)
    route = [rng.random() for _ in range(n)]
    served_wrong = served_crash = 0
    minute_counts = [[0, 0] for _ in range(ROLLOUT_MINUTES)]   # [errors, invocations]
    stopped_at = None
    for i, (crash, wrong) in enumerate(flags):
        minute = i * ROLLOUT_MINUTES // n
        counts = minute_counts[minute]
        counts[1] += 1
        if route[i] < min(1.0, STEP_PER_MINUTE * (minute + 1)):
            served_crash += crash
            served_wrong += wrong
            counts[0] += crash
        end_of_minute = i + 1 == n or (i + 1) * ROLLOUT_MINUTES // n != minute
        if alarm and end_of_minute and counts[0] / counts[1] > ALARM_THRESHOLD:
            stopped_at = minute
            break
    return {"alarm_fired": stopped_at is not None, "stopped_after_minute": stopped_at,
            "wrong_served": served_wrong, "crashes_served": served_crash,
            "wrong_total": sum(w for _, w in flags)}
