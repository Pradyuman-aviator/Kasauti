"""Judge playground service (§13.1): try Kasauti on your own edit, with the real engine.

`handle(request, session=...)` takes a JSON request and returns
`{"status": <http status>, "body": <dict>}`. Actions:

- `presets`: the starting points (flagship N1, pricing unit slip N2, scope S6,
  tamper, AllAtOnce) with their editable inputs.
- `verify` {profile, candidate}: the local Stage 1 engine (`kasauti.verify.engine.verify`)
  replays the demo corpus (capped at 600 requests) under the profile's baseline
  and the candidate; a BLOCKED verdict runs corrective repair
  (`kasauti.repair.search.repair`). Same shape as `kasauti demo N1 --json`, plus
  a short summary.
- `deploy` {profile, candidate, strategy, tamper}: verifies again (never trusts the
  client), attests a PASS with the playground's own signing key, and deploys
  through the broker into an in-memory AppConfig whose PRE_START_DEPLOYMENT
  extension is the real Stage 2. Refusals come back with their reasons.
- `scope` {pending_delete}: the S6 scope check on the nightly cleanup plan.

Safety: input is JSON only, at most 64 KB, and schema-checked against the
profile; no user input is ever executed, imported or evaluated, only read as
config values by the fixed demo handlers. Everything about payments here is
SIMULATED: the Chillar Pay services, the traffic and the AppConfig are stand-ins.
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import math
import os
import re
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache, lru_cache
from pathlib import Path
from typing import Any

from demo.chillar_pay import data, price_quote, score_payment
from demo.chillar_pay.change_requests import V43_CHANGE_REQUEST
from kasauti.compare.contract import Contract
from kasauti.playground.limits import LimitExceeded, Limits

log = logging.getLogger("kasauti.playground")
MAX_BODY_BYTES = 64 * 1024
CORPUS_CAP = 600
MAX_REPAIR_UNITS = 400
APP = "chillar-pay-playground"          # a separate AppConfig application from the demo's chillar-pay
ENV = "prod"
CONTRACTS = Path(__file__).resolve().parents[2] / "demo" / "chillar_pay" / "contracts"
SIMULATED = ("SIMULATED: Chillar Pay is fictional; payments, traffic and AppConfig here are stand-ins. "
             "Counts are MEASURED on that simulated traffic.")
STRATEGIES = {
    "lin20-5m": {"GrowthType": "LINEAR", "GrowthFactor": 20, "DeploymentDurationInMinutes": 5,
                 "FinalBakeTimeInMinutes": 5},
    "AllAtOnce": {"GrowthType": "LINEAR", "GrowthFactor": 100, "DeploymentDurationInMinutes": 0,
                  "FinalBakeTimeInMinutes": 10},
}
DECISIONS = ("APPROVE", "STEP_UP", "DECLINE")
FALLBACKS = ("step_up", "inherit")
CATEGORY_KEY = re.compile(r"^[0-9]{4}$")
MANDATE_ID = re.compile(r"^md[0-9]{5}$")


class BadRequest(Exception):
    status = 400


# ---- input parsing and schema checks ----------------------------------------------------------

def _reject_constant(name: str) -> Any:
    raise BadRequest(f"{name} is not valid JSON here; use finite numbers")


def parse_body(raw: bytes | str | None) -> dict[str, Any]:
    """Parse a request body: JSON object only, at most 64 KB."""
    if raw is None or raw == b"" or raw == "":
        return {}
    data_bytes = raw.encode("utf-8") if isinstance(raw, str) else bytes(raw)
    if len(data_bytes) > MAX_BODY_BYTES:
        raise BadRequest(f"Request is {len(data_bytes):,} bytes; the playground accepts at most "
                         f"{MAX_BODY_BYTES:,} bytes of JSON")
    try:
        obj = json.loads(data_bytes.decode("utf-8"), parse_constant=_reject_constant)
    except UnicodeDecodeError:
        raise BadRequest("Request body must be UTF-8 JSON") from None
    except json.JSONDecodeError as exc:
        raise BadRequest(f"Request body is not valid JSON: {exc.msg} at line {exc.lineno} column {exc.colno}") from None
    if not isinstance(obj, dict):
        raise BadRequest("Request body must be a JSON object, e.g. {\"action\": \"presets\"}")
    return obj


def _num(v: Any, where: str, lo: float, hi: float) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise BadRequest(f"{where} must be a number, got {type(v).__name__}")
    if not lo <= v <= hi:
        raise BadRequest(f"{where} must be between {lo:g} and {hi:g}, got {v:g}")
    return v


def _obj(v: Any, where: str, keys: set[str], required: set[str] | None = None) -> dict[str, Any]:
    if not isinstance(v, dict):
        raise BadRequest(f"{where} must be a JSON object, got {type(v).__name__}")
    extra = set(v) - keys
    if extra:
        raise BadRequest(f"{where} has unknown key(s): {', '.join(sorted(map(str, extra)))}. "
                         f"Allowed: {', '.join(sorted(keys))}")
    missing = (required if required is not None else keys) - set(v)
    if missing:
        raise BadRequest(f"{where} is missing: {', '.join(sorted(missing))}")
    return v


def _categories(v: Any, where: str, check: Callable[[Any, str], None]) -> None:
    if not isinstance(v, dict) or not v:
        raise BadRequest(f"{where} must be a non-empty JSON object keyed by 4-digit merchant category code")
    if len(v) > 200:
        raise BadRequest(f"{where} has {len(v)} entries; at most 200")
    for k, cat in v.items():
        if not CATEGORY_KEY.match(k):
            raise BadRequest(f"{where} key {k[:20]!r} must be a 4-digit merchant category code")
        check(cat, f"{where}.{k}")


def validate_risk_features(c: Any) -> None:
    _obj(c, "candidate", {"device_rules", "categories"})
    dr = _obj(c["device_rules"], "candidate.device_rules", {"new_device"})
    nd = _obj(dr["new_device"], "candidate.device_rules.new_device", {"velocity_limit_per_hour", "fallback"})
    v = nd["velocity_limit_per_hour"]
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 10_000:
        raise BadRequest("candidate.device_rules.new_device.velocity_limit_per_hour must be an integer 0..10000 "
                         "(0 means no limit)")
    if nd["fallback"] not in FALLBACKS:
        raise BadRequest(f"candidate.device_rules.new_device.fallback must be one of {', '.join(FALLBACKS)}")

    def cat(x: Any, where: str) -> None:
        _obj(x, where, {"base_risk", "step_up_threshold", "decline_threshold", "default_decision"})
        for k in ("base_risk", "step_up_threshold", "decline_threshold"):
            _num(x[k], f"{where}.{k}", -10.0, 10.0)
        if x["default_decision"] not in DECISIONS:
            raise BadRequest(f"{where}.default_decision must be one of {', '.join(DECISIONS)}")

    _categories(c["categories"], "candidate.categories", cat)


def validate_pricing(c: Any) -> None:
    _obj(c, "candidate", {"default", "categories"})
    _num(_obj(c["default"], "candidate.default", {"mdr_rate"})["mdr_rate"], "candidate.default.mdr_rate", 0.0, 100.0)

    def cat(x: Any, where: str) -> None:
        _num(_obj(x, where, {"mdr_rate"})["mdr_rate"], f"{where}.mdr_rate", 0.0, 100.0)

    _categories(c["categories"], "candidate.categories", cat)


# ---- profiles ----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Profile:
    name: str
    handler: Callable[..., Any]
    baseline: Callable[[], dict[str, Any]]
    baseline_version: int
    contract_file: str
    validate: Callable[[Any], None]
    change_request: dict[str, Any] | None = None


PROFILES = {
    "risk-features": Profile("risk-features", score_payment.handler, data.risk_features_v42, 42,
                             "risk-features.yaml", validate_risk_features, V43_CHANGE_REQUEST),
    "pricing": Profile("pricing", price_quote.handler, data.pricing_v1, 1, "pricing.yaml", validate_pricing),
}


@cache
def _baseline_json(profile: str) -> str:
    return json.dumps(PROFILES[profile].baseline(), sort_keys=True)


def baseline(profile: str) -> dict[str, Any]:
    return json.loads(_baseline_json(profile))


@cache
def contract(profile: str) -> Contract:
    return Contract.load(CONTRACTS / PROFILES[profile].contract_file)


@lru_cache(maxsize=1)
def corpus() -> tuple[dict[str, Any], ...]:
    return tuple(data.traffic(CORPUS_CAP))


def policy_digest(profile: str) -> str:
    return hashlib.sha256(json.dumps(contract(profile).raw, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _profile(payload: dict[str, Any]) -> Profile:
    name = payload.get("profile", "risk-features")
    if not isinstance(name, str) or name not in PROFILES:
        raise BadRequest(f"profile must be one of {', '.join(PROFILES)}")
    return PROFILES[name]


def _candidate(payload: dict[str, Any], prof: Profile) -> dict[str, Any]:
    if "candidate" not in payload:
        raise BadRequest("candidate is required: the full config JSON you want to ship (start from a preset)")
    cand = payload["candidate"]
    prof.validate(cand)
    return copy.deepcopy(cand)


# ---- verify ------------------------------------------------------------------------------------

_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()
_cache_lock = threading.Lock()


def _key(profile: str, cand: dict[str, Any]) -> str:
    return hashlib.sha256(f"{profile}\n{json.dumps(cand, sort_keys=True)}".encode()).hexdigest()


def run_verify(prof: Profile, cand: dict[str, Any]) -> dict[str, Any]:
    """Run the real engine (and repair when BLOCKED). Cached by content for repeat deploys."""
    from kasauti.repair.search import repair
    from kasauti.verify.engine import VerifyInput, verify

    key = _key(prof.name, cand)
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return copy.deepcopy(_cache[key])
    inp = VerifyInput(
        handler=prof.handler, profile=prof.name, baseline=baseline(prof.name), candidate=cand,
        corpus=list(corpus()), contract=contract(prof.name), change_request=prof.change_request,
        request_class=data.request_class, baseline_version=prof.baseline_version,
        candidate_version=prof.baseline_version + 1)
    res = verify(inp)
    out: dict[str, Any] = {"verify": res.record}
    if res.blocking:
        from kasauti.diff.units import diff

        n_units = len(diff(inp.baseline, inp.candidate))
        if n_units > MAX_REPAIR_UNITS:
            out["repair"] = {"options": [], "note": f"{n_units} changed paths; the playground repairs at most "
                                                    f"{MAX_REPAIR_UNITS}. Run the CLI for larger edits."}
        else:
            rep = repair(inp)
            out["repair"] = rep.to_json()
            for o, j in zip(rep.options, out["repair"]["options"], strict=True):
                j["candidate"] = o.config          # so a judge can deploy a repair in one click
    with _cache_lock:
        _cache[key] = copy.deepcopy(out)
        while len(_cache) > 32:
            _cache.popitem(last=False)
    return out


def _summary(prof: Profile, out: dict[str, Any]) -> dict[str, Any]:
    rec = out["verify"]
    rep = out.get("repair") or {}
    return {
        "profile": prof.name,
        "verdict": rec["verdict"],
        "reasons": rec["reasons"],
        "repairs": [{"option": o["option"], "revert": o["revert"], "kept": o["kept"], "of": o["of"],
                     "label": f"kept {o['kept']} of {o['of']}", "verdict": o["verdict"]}
                    for o in rep.get("options", [])],
        "corpus": {"requests": rec["coverage"]["requests"], "label": "SIMULATED traffic, MEASURED counts"},
        "baseline_version": prof.baseline_version,
        "simulated": SIMULATED,
    }


def action_verify(payload: dict[str, Any], session: str, limits: Limits) -> dict[str, Any]:
    _only(payload, {"action", "profile", "candidate"})
    prof = _profile(payload)
    cand = _candidate(payload, prof)
    limits.spend(session)
    out = run_verify(prof, cand)
    return {**_summary(prof, out), **out}


# ---- deploy ------------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def playground_signer() -> Any:
    """The playground's own signing key, never the demo's or production's.

    In AWS set KASAUTI_PLAYGROUND_KMS_KEY_ID to a dedicated KMS key; locally a
    fresh P-256 key is generated per process.
    """
    kms_key = os.environ.get("KASAUTI_PLAYGROUND_KMS_KEY_ID")
    if kms_key:
        from kasauti.attest.signer import KmsSigner

        return KmsSigner(kms_key)
    from kasauti.attest.signer import LocalSigner

    return LocalSigner(keyid="kasauti-playground-local")


def tamper(profile: str, cand: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Change one field after signing, the way an attacker or a careless hand would."""
    t = copy.deepcopy(cand)
    if profile == "risk-features":
        first = sorted(t["categories"])[0]
        old = t["categories"][first]["decline_threshold"]
        t["categories"][first]["decline_threshold"] = 0.99 if old != 0.99 else 0.98
        return t, f"categories.{first}.decline_threshold {old} -> {t['categories'][first]['decline_threshold']}"
    old = t["default"]["mdr_rate"]
    t["default"]["mdr_rate"] = round(old * 10 + 0.01, 6)
    return t, f"default.mdr_rate {old} -> {t['default']['mdr_rate']}"


def _as_bytes(cfg: dict[str, Any]) -> bytes:
    return json.dumps(cfg, sort_keys=True).encode()


def action_deploy(payload: dict[str, Any], session: str, limits: Limits) -> dict[str, Any]:
    from kasauti.attest.signer import sign_statement
    from kasauti.attest.statement import build_statement
    from kasauti.attest.verifier import load_public_key
    from kasauti.broker.broker import Broker, BrokerRefusal, strategy_digest
    from kasauti.broker.fake_appconfig import FakeAppConfig
    from kasauti.enforce.extension import KasautiRefusal, enforce
    from kasauti.enforce.memory_deps import MemoryDeps

    _only(payload, {"action", "profile", "candidate", "strategy", "tamper"})
    prof = _profile(payload)
    cand = _candidate(payload, prof)
    strategy = payload.get("strategy", "lin20-5m")
    if not isinstance(strategy, str) or strategy not in STRATEGIES:
        raise BadRequest(f"strategy must be one of {', '.join(STRATEGIES)}")
    do_tamper = payload.get("tamper", False)
    if not isinstance(do_tamper, bool):
        raise BadRequest("tamper must be true or false")
    limits.spend(session)

    out = run_verify(prof, cand)
    result: dict[str, Any] = {**_summary(prof, out), "strategy": strategy, "app": APP, "environment": ENV,
                              "deployed": False, "steps": []}
    steps: list[dict[str, Any]] = result["steps"]
    verdict = out["verify"]["verdict"]
    if verdict != "PASS":
        steps.append({"step": "attest", "outcome": "REFUSED",
                      "reason": f"Kasauti: verdict {verdict}; nothing is attested, so the broker and Stage 2 "
                                f"would refuse this content. Try a repair option."})
        result["repair"] = out.get("repair")
        return result

    signer = playground_signer()
    deps = MemoryDeps(public_key=load_public_key(signer.public_key_der()), strategies=STRATEGIES)
    deps.state[(APP, ENV, prof.name)] = {"env_name": ENV, "policy_digest": policy_digest(prof.name),
                                         "baseline_version": prof.baseline_version}
    version = prof.baseline_version + 1
    content = _as_bytes(cand)
    contents = {(APP, prof.name, version): content}
    appconfig = FakeAppConfig(contents, STRATEGIES)
    appconfig.extension = lambda ev: enforce(ev, deps)
    broker = Broker(deps, appconfig)

    st = build_statement(
        app=APP, profile=prof.name, version=version, content=content,
        environment={"id": ENV, "name": ENV}, purpose="deploy",
        baseline={"version": prof.baseline_version},
        policy={"id": f"pol_{prof.name}", "digest": policy_digest(prof.name)}, verdict="PASS",
        deployment={"strategyId": strategy, "strategyDigest": strategy_digest(STRATEGIES[strategy])},
        verifier={"id": "kasauti-playground", "keyid": signer.keyid})
    sha = hashlib.sha256(content).hexdigest()
    att_id = f"att_{sha[:8]}_{ENV}"
    deps.attestations[(APP, ENV, prof.name, sha)] = (att_id, sign_statement(st, signer).to_json())
    steps.append({"step": "attest", "outcome": "SIGNED", "attestation": att_id, "sha256": sha,
                  "keyid": signer.keyid, "strategy": strategy})

    def attempt(label: str, fn: Callable[[], Any]) -> bool:
        try:
            r = fn()
            steps.append({"step": label, "outcome": "ALLOWED", "deployment_number": getattr(r, "deployment_number", r),
                          "action_state": getattr(r, "state", None)})
            return True
        except (BrokerRefusal, KasautiRefusal) as exc:
            steps.append({"step": label, "outcome": "REFUSED", "by": type(exc).__name__, "reason": str(exc)})
            return False

    if do_tamper:
        bad, what = tamper(prof.name, cand)
        contents[(APP, prof.name, version + 1)] = _as_bytes(bad)
        result["tampered"] = what
        attempt(f"broker deploy v{version + 1} (one field changed after signing: {what})",
                lambda: broker.deploy(app=APP, env=ENV, profile=prof.name, version=version + 1,
                                      content=_as_bytes(bad), strategy_id=strategy, deployer="role/judge"))
        attempt(f"direct StartDeployment of v{version + 1}, bypassing the broker (Stage 2 decides)",
                lambda: appconfig.direct_start(app=APP, env=ENV, profile=prof.name, version=version + 1,
                                               strategy=strategy, description="manual",
                                               latest_deployment_number=None))
        return result

    ok = attempt(f"broker deploy v{version} with {strategy}",
                 lambda: broker.deploy(app=APP, env=ENV, profile=prof.name, version=version, content=content,
                                       strategy_id=strategy, deployer="role/judge"))
    result["deployed"] = ok
    if not ok:
        attempt(f"direct StartDeployment of v{version} with {strategy}, bypassing the broker (Stage 2 decides)",
                lambda: appconfig.direct_start(app=APP, env=ENV, profile=prof.name, version=version,
                                               strategy=strategy, description="manual",
                                               latest_deployment_number=None))
    return result


# ---- scope (S6) --------------------------------------------------------------------------------

def action_scope(payload: dict[str, Any], session: str, limits: Limits) -> dict[str, Any]:
    from demo.chillar_pay import nightly_cleanup
    from demo.scope_scenarios import AUTHZ, CASCADES, HARD_LIMITS, inventory, plan
    from kasauti.scope.effect import measure

    _only(payload, {"action", "pending_delete"})
    pending = payload.get("pending_delete", [])
    if not isinstance(pending, list) or len(pending) > 100:
        raise BadRequest("pending_delete must be a list of at most 100 mandate ids like \"md00042\"")
    for p in pending:
        if not isinstance(p, str) or not MANDATE_ID.match(p):
            raise BadRequest("pending_delete must contain mandate ids like \"md00042\"")
    limits.spend(session)
    r = measure(nightly_cleanup.run, plan(list(pending)), inventory(), CASCADES, AUTHZ, HARD_LIMITS,
                author="role/cleanup-agent")
    j = r.to_json()
    targets = list(r.target_set)
    j.pop("target_set", None)
    return {**j, "target_count": len(targets), "target_examples": targets[:10],
            "simulated": "SIMULATED: a fictional mandate inventory of 4,306 resources."}


# ---- presets -----------------------------------------------------------------------------------

def presets() -> dict[str, Any]:
    from demo.gate_world import repaired_v43

    v42 = baseline("risk-features")
    v43 = data.risk_features_v43(v42)
    return {"presets": [
        {"id": "N1", "title": "Flagship: risk-features v42 -> v43 (154 edits, two interact)", "action": "verify",
         "payload": {"profile": "risk-features", "candidate": v43},
         "expect": "BLOCKED; repair 1 reverts both device edits (152 of 154) and passes, "
                   "repairs 2-3 keep 153 of 154 but need a human",
         "hint": "Set device_rules.new_device.fallback back to \"step_up\" and velocity_limit_per_hour back "
                 "to 6, then verify again. Reverting only the fallback goes to a human: the velocity edit "
                 "was never declared and IA-12 does not cover device rules."},
        {"id": "N2", "title": "Pricing unit slip: mdr_rate 0.018 -> 1.8 for category 5411", "action": "verify",
         "payload": {"profile": "pricing", "candidate": data.pricing_v2_unit_slip(baseline("pricing"))},
         "expect": "BLOCKED by the fee-at-most-3-percent invariant"},
        {"id": "S6", "title": "Scope: cleanup plan with an empty selector", "action": "scope",
         "payload": {"pending_delete": []},
         "expect": "BLOCKED: effect 1,100 of 4,306, authorized at most 5"},
        {"id": "TAMPER", "title": "Tamper: change one field after signing", "action": "deploy",
         "payload": {"profile": "risk-features", "candidate": repaired_v43(), "strategy": "lin20-5m",
                     "tamper": True},
         "expect": "the broker and Stage 2 both refuse the changed content"},
        {"id": "ALLATONCE", "title": "AllAtOnce: a verified config with a forbidden rollout", "action": "deploy",
         "payload": {"profile": "risk-features", "candidate": repaired_v43(), "strategy": "AllAtOnce"},
         "expect": "refused: AllAtOnce is not allowed in prod"},
    ], "baselines": {name: {"version": p.baseline_version, "config": baseline(name)}   # for "diff vs baseline"
                     for name, p in PROFILES.items()},
       "limits": {"max_body_bytes": MAX_BODY_BYTES, "corpus_requests": CORPUS_CAP,
                  "verifications_per_10_min": 5}, "simulated": SIMULATED}


# ---- dispatch ----------------------------------------------------------------------------------

def _only(payload: dict[str, Any], keys: set[str]) -> None:
    extra = set(payload) - keys
    if extra:
        raise BadRequest(f"unknown field(s): {', '.join(sorted(map(str, extra)))}. "
                         f"Allowed: {', '.join(sorted(keys - {'action'}))}")


ACTIONS: dict[str, Callable[[dict[str, Any], str, Limits], dict[str, Any]]] = {
    "verify": action_verify, "deploy": action_deploy, "scope": action_scope,
}
_default_limits = Limits()


def handle(request: dict[str, Any] | bytes | str | None, *, session: str = "local",
           limits: Limits | None = None, action: str | None = None) -> dict[str, Any]:
    """Serve one playground request. Never raises: errors come back as 4xx/5xx bodies."""
    limits = limits or _default_limits
    try:
        limits.check_enabled()
        payload = request if isinstance(request, dict) else parse_body(request)
        act = action or payload.get("action")
        if act is None:
            raise BadRequest(f"action is required: one of presets, {', '.join(ACTIONS)}")
        if not isinstance(act, str) or (act != "presets" and act not in ACTIONS):
            raise BadRequest(f"unknown action; use one of presets, {', '.join(ACTIONS)}")
        if act == "presets":
            return {"status": 200, "body": presets()}
        return {"status": 200, "body": ACTIONS[act](payload, session, limits)}
    except BadRequest as exc:
        return {"status": 400, "body": {"error": str(exc)}}
    except LimitExceeded as exc:
        body: dict[str, Any] = {"error": exc.message}
        if exc.retry_after is not None:
            body["retry_after"] = exc.retry_after
        return {"status": exc.status, "body": body}
    except RecursionError:
        return {"status": 400, "body": {"error": "Request JSON is nested too deeply"}}
    except Exception as exc:  # never leak internals to the browser
        log.exception("playground request failed")
        return {"status": 500, "body": {"error": f"Internal error ({type(exc).__name__}); nothing was deployed"}}
