"""N10: a WAF rule with catastrophic backtracking (SIMULATED).

Source postmortem: Cloudflare, 2 Jul 2019, "Details of the Cloudflare outage on
July 2, 2019". A new managed rule contained `.*(?:.*=.*)`; its backtracking
exhausted CPU on every core serving HTTP.

Wall time is noisy, so the matcher here is a tiny backtracking engine (literal
characters, `.`, and `*`) that counts its steps and stops at a fixed budget.
The step count is the deterministic cost the contract compares. Inputs are
capped at 32 characters so tests stay fast; the growth is the point, not the
size.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from kasauti.configaccess import get_config

MAX_INPUT = 32
STEP_BUDGET = 50_000


class _Budget(Exception):
    pass


def _tokens(pattern: str) -> list[tuple[str, bool]]:
    out: list[tuple[str, bool]] = []
    for ch in pattern:
        if ch == "*" and out:
            out[-1] = (out[-1][0], True)
        else:
            out.append((ch, False))
    return out


def match(pattern: str, text: str, budget: int = STEP_BUDGET) -> tuple[bool, int]:
    """Full match of ``pattern`` against ``text``; returns (matched, steps). Stops at ``budget``."""
    toks, steps = _tokens(pattern), 0

    def m(ti: int, si: int) -> bool:
        nonlocal steps
        steps += 1
        if steps > budget:
            raise _Budget
        if ti == len(toks):
            return si == len(text)
        ch, star = toks[ti]
        if star:                                 # greedy, then backtrack one character at a time
            j = si
            while j < len(text) and (ch == "." or text[j] == ch):
                j += 1
            return any(m(ti + 1, k) for k in range(j, si - 1, -1))
        return si < len(text) and (ch == "." or text[si] == ch) and m(ti + 1, si + 1)

    try:
        return m(0, 0), steps
    except _Budget:
        return False, budget


def inspect(event: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    text = event["query"][:MAX_INPUT]
    steps, hit = 0, None
    for rule in cfg["rules"]:
        matched, used = match(rule["pattern"], text)
        steps += used
        if matched and hit is None:
            hit = rule["id"]
    return {"action": "block" if hit else "allow", "rule": hit, "cost": {"regex_steps": steps}}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": inspect(event, get_config("waf-rules"))}


def rules_v1() -> dict[str, Any]:
    return {"rules": [{"id": "100015", "pattern": ".*<script.*"},
                      {"id": "100173", "pattern": ".*union.*select.*"}]}


def rules_v2_backtracking(v1: dict[str, Any] | None = None) -> dict[str, Any]:
    """The new XSS rule, reduced to the part that backtracks: `.*.*=.*` plus a literal it never finds."""
    v2 = copy.deepcopy(v1 or rules_v1())
    v2["rules"].append({"id": "100035", "pattern": ".*.*=.*;alert"})
    return v2


def traffic(n: int = 150, seed: int = 702) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    keys, vals = ["q", "page", "id", "sort", "lang", "ref"], ["shoes", "42", "asc", "en", "home", "upi"]
    out = []
    for i in range(n):
        parts = [f"{rng.choice(keys)}={rng.choice(vals)}" for _ in range(rng.randint(1, 4))]
        out.append({"id": f"http_{i:04d}", "query": "&".join(parts)})
    return out
