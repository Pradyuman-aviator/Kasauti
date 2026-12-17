"""Desired / validated / deployed / served: the four-state reconciler (§7.10).

Pure logic. The caller reads the states (see ``aws_reader``) and passes them in;
nothing here talks to AWS. Times are epoch seconds. Versions are compared as
strings, because AppConfig returns ``ConfigurationVersion`` as a string while
broker intents and telemetry may carry integers.

Rules (one ``Mismatch`` each):

==============================  ========  =============================================
kind                            severity  when
==============================  ========  =============================================
desired_not_validated           info      a version was requested but has no valid
                                          attestation yet (waiting, or BLOCKED)
deployed_without_attestation    alert     AppConfig completed a deployment of a version
                                          that was never validated: a gate incident
validated_not_deployed          info      attested, not yet deployed
within_grace                    info      deployed less than the grace period ago;
                                          served telemetry is not judged yet
no_served_telemetry             info      grace is over but no consumer reported which
                                          version it used; cannot promote to LPG
served_lags_deployed            alert     after the grace period some request class
                                          is served the deployed version on < 99% of
                                          requests; the snapshot is NOT LPG-eligible
served_stragglers               info      a few requests still use another version,
                                          but every class is at or above 99%
served_never_deployed           alert     consumers report a version AppConfig never
                                          deployed here (bundled fallback, stale file)
==============================  ========  =============================================

Grace period = 2 x poll interval (AppConfig agent default 45 s) + the longest
cache TTL any consumer declares for this profile (or a value derived from it).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

INFO = "info"
ALERT = "alert"
DEFAULT_POLL_INTERVAL_S = 45
LPG_THRESHOLD = 0.99


@dataclass(frozen=True)
class ServedRecord:
    """One served-version telemetry record: how many requests a function served from a version."""

    function: str
    function_version: str
    profile: str
    version: Any
    count: int
    window_end: float
    request_class: str | None = None

    @property
    def klass(self) -> str:
        """The request class the 99% rule is applied to (the function when no class is reported)."""
        return self.request_class or self.function


@dataclass(frozen=True)
class Deployment:
    """A COMPLETE AppConfig deployment of ``version`` for this (app, env, profile)."""

    version: Any
    completed_at: float
    number: int | None = None


@dataclass(frozen=True)
class Mismatch:
    kind: str
    severity: str
    version: str | None
    message: str
    detail: dict[str, Any] = field(default_factory=dict)

    @property
    def is_alert(self) -> bool:
        return self.severity == ALERT

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LpgDecision:
    """Whether a deployed snapshot may be promoted to last-proven-good."""

    eligible: bool
    version: str | None
    shares: dict[str, dict[str, Any]]
    reasons: list[str]

    def __bool__(self) -> bool:
        return self.eligible

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


def _v(version: Any) -> str | None:
    return None if version is None else str(version)


def _vkey(version: str) -> tuple[int, Any]:
    return (0, int(version)) if version.isdigit() else (1, version)


def grace_period_s(poll_interval_s: float = DEFAULT_POLL_INTERVAL_S, cache_ttl_s: float = 0) -> float:
    """2 x poll interval + the longest declared cache TTL."""
    return 2 * poll_interval_s + cache_ttl_s


def current_deployment(deployed: Sequence[Deployment]) -> Deployment | None:
    """The deployment that completed last (ties broken by deployment number)."""
    if not deployed:
        return None
    return max(deployed, key=lambda d: (d.completed_at, d.number or 0))


def served_shares(records: Iterable[ServedRecord], version: Any) -> dict[str, dict[str, Any]]:
    """Per request class: requests served from ``version``, total requests, share, other versions."""
    target = _v(version)
    out: dict[str, dict[str, Any]] = {}
    for r in records:
        c = out.setdefault(r.klass, {"target": 0, "total": 0, "other": {}})
        c["total"] += r.count
        if _v(r.version) == target:
            c["target"] += r.count
        else:
            c["other"][_v(r.version)] = c["other"].get(_v(r.version), 0) + r.count
    for c in out.values():
        c["share"] = c["target"] / c["total"] if c["total"] else 0.0
    return out


def lpg_eligible(
    version: Any,
    deployed_at: float,
    served: Iterable[ServedRecord],
    now: float,
    poll_interval_s: float = DEFAULT_POLL_INTERVAL_S,
    cache_ttl_s: float = 0,
    *,
    classes: Iterable[str] | None = None,
    threshold: float = LPG_THRESHOLD,
) -> LpgDecision:
    """A snapshot is LPG-eligible only if, after the grace period, ``version`` is served on
    at least ``threshold`` of requests in each affected class.

    ``classes`` lists the affected request classes; a class with no reported traffic is not
    proven. Without ``classes`` every class that reported traffic must pass, and at least one
    must have reported.
    """
    target = _v(version)
    grace_end = deployed_at + grace_period_s(poll_interval_s, cache_ttl_s)
    if now < grace_end:
        return LpgDecision(False, target, {}, [f"grace period not over ({grace_end - now:.0f} s left)"])
    shares = served_shares((r for r in served if r.window_end >= grace_end), target)
    need = sorted(set(classes) if classes is not None else set(shares))
    reasons: list[str] = []
    if not need:
        reasons.append("no served-version telemetry after the grace period")
    for c in need:
        s = shares.get(c)
        if not s or not s["total"]:
            reasons.append(f"class {c}: no requests reported after the grace period")
        elif s["share"] < threshold:
            reasons.append(f"class {c}: v{target} served on {s['target']} of {s['total']} requests "
                           f"({s['share']:.1%}), needs >= {threshold:.0%}")
    return LpgDecision(not reasons, target, shares, reasons)


def reconcile(
    desired: Any,
    validated: Iterable[Any],
    deployed: Sequence[Deployment],
    served: Iterable[ServedRecord],
    now: float,
    poll_interval_s: float = DEFAULT_POLL_INTERVAL_S,
    cache_ttl_s: float = 0,
    *,
    since: float | None = None,
    lpg_classes: Iterable[str] | None = None,
    threshold: float = LPG_THRESHOLD,
) -> list[Mismatch]:
    """Compare the four states and return every mismatch (alerts and info).

    ``desired`` is the latest requested version (or None), ``validated`` the versions with a
    valid attestation for this environment, ``deployed`` the COMPLETE deployments (history,
    any order), ``served`` the telemetry records for this profile. Deployments completed before
    ``since`` are not checked for attestations (e.g. those made before Kasauti was installed).
    """
    served = list(served)
    valid = {_v(v) for v in validated}
    deployed_versions = {_v(d.version) for d in deployed}
    cur = current_deployment(deployed)
    out: list[Mismatch] = []

    want = _v(desired)
    if want is not None and want not in valid:
        out.append(Mismatch("desired_not_validated", INFO, want,
                            f"v{want} requested; waiting for verification or blocked"))

    seen: set[str] = set()
    for d in sorted(deployed, key=lambda d: (d.completed_at, d.number or 0)):
        v = _v(d.version)
        if v in valid or v in seen or (since is not None and d.completed_at < since):
            continue
        seen.add(v)
        out.append(Mismatch("deployed_without_attestation", ALERT, v,
                            f"GATE INCIDENT: v{v} deployed (deployment {d.number}) without an attestation "
                            f"for this environment",
                            {"deployment": d.number, "completed_at": d.completed_at}))

    for v in sorted(valid - deployed_versions, key=_vkey):
        out.append(Mismatch("validated_not_deployed", INFO, v, f"v{v} attested, not yet deployed"))

    if cur is not None:
        out.extend(_served_vs_deployed(cur, served, now, poll_interval_s, cache_ttl_s, lpg_classes, threshold))

    never: dict[str, dict[str, Any]] = {}
    for r in served:
        v = _v(r.version)
        if v not in deployed_versions:
            n = never.setdefault(v, {"requests": 0, "functions": set()})
            n["requests"] += r.count
            n["functions"].add(f"{r.function}:{r.function_version}")
    for v in sorted(never, key=_vkey):
        fns = sorted(never[v]["functions"])
        out.append(Mismatch("served_never_deployed", ALERT, v,
                            f"v{v} served on {never[v]['requests']} requests by {', '.join(fns)} but never "
                            f"deployed by AppConfig here (bundled fallback or stale file?)",
                            {"requests": never[v]["requests"], "functions": fns}))
    return out


def _served_vs_deployed(cur: Deployment, served: list[ServedRecord], now: float, poll: float, ttl: float,
                        classes: Iterable[str] | None, threshold: float) -> list[Mismatch]:
    v = _v(cur.version)
    grace = grace_period_s(poll, ttl)
    age = now - cur.completed_at
    if age < grace:
        return [Mismatch("within_grace", INFO, v,
                         f"v{v} deployed {age:.0f} s ago; served versions are judged after the {grace:.0f} s "
                         f"grace period (2 x {poll:g} s poll + {ttl:g} s cache TTL)",
                         {"grace_s": grace, "age_s": age})]
    dec = lpg_eligible(cur.version, cur.completed_at, served, now, poll, ttl, classes=classes, threshold=threshold)
    detail = {"grace_s": grace, "lpg": dec.to_json()}
    lagging = {c: s for c, s in dec.shares.items() if s["other"]}
    if not dec.shares and not dec.eligible:
        return [Mismatch("no_served_telemetry", INFO, v,
                         f"v{v} deployed but no consumer reported its served version after the grace period; "
                         f"not LPG-eligible", detail)]
    if not dec.eligible:
        parts = []
        for c, s in sorted(dec.shares.items()):
            if s["share"] < threshold:
                old = ", ".join(f"v{o} on {n}" for o, n in sorted(s["other"].items(), key=lambda kv: kv[1],
                                                                    reverse=True))
                parts.append(f"{c}: v{v} on {s['target']} of {s['total']} ({s['share']:.1%}); {old}")
        parts += [r for r in dec.reasons if "no requests" in r]
        return [Mismatch("served_lags_deployed", ALERT, v,
                         f"v{v} deployed {age:.0f} s ago (grace {grace:.0f} s) but not served: "
                         f"{'; '.join(parts)}. Not LPG-eligible", detail)]
    if lagging:
        return [Mismatch("served_stragglers", INFO, v,
                         f"v{v} served on >= {threshold:.0%} of requests in every class; a few still use "
                         f"other versions", detail)]
    return []
