"""Adversarial stress suite for the deployment gate (attestation, broker, Stage 2), all local.

Every case builds a fresh `demo.gate_world` world (in-memory deps, fake AppConfig whose
StartDeployment runs the real Stage 2 extension), applies one attack or one legitimate
flow, and records what the gate did:

  ALLOW   the deployment landed (or `enforce` returned Allowed)
  REFUSE  BrokerRefusal / KasautiRefusal, or the broker returned a non-SUBMITTED action,
          and nothing was deployed
  CRASH   any other exception escaped (a bug: the gate must refuse with its own type)

`hit` is True when `got == expected` and the case's invariants held (for example, no
duplicate deployments after an ambiguous response).

    python -m bench.stress_gate
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
from collections.abc import Callable
from typing import Any

from cryptography.hazmat.primitives.asymmetric import ec

from demo.gate_world import APP, PROFILE, STRATEGIES, World, build_world
from kasauti.attest.dsse import PAYLOAD_TYPE, canonical, pae
from kasauti.attest.signer import LocalSigner, sign_statement
from kasauti.attest.statement import build_statement
from kasauti.broker.broker import BrokerRefusal, strategy_digest
from kasauti.broker.fake_appconfig import ConflictException
from kasauti.enforce.extension import Allowed, KasautiRefusal, enforce

REFUSALS = (BrokerRefusal, KasautiRefusal)


# ---- helpers -------------------------------------------------------------------------------------

def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def statement(w: World, *, content: bytes | None = None, version: Any = 43, env: str = "prod",
              env_name: str | None = None, strategy: str = "lin20-5m", policy_digest: str = "pd1",
              purpose: str = "repair", verdict: str = "PASS", baseline: Any = 42, **kw: Any) -> dict[str, Any]:
    content = w.v43 if content is None else content
    return build_statement(
        app=APP, profile=PROFILE, version=version, content=content,
        environment={"id": env, "name": env_name or env}, purpose=purpose,
        baseline={"version": baseline}, policy={"id": "pol_88", "digest": policy_digest}, verdict=verdict,
        deployment={"strategyId": strategy, "strategyDigest": strategy_digest(STRATEGIES[strategy])}, **kw)


def index(w: World, envelope: dict[str, Any] | Any, *, content: bytes | None = None, env: str = "prod",
          att_id: str = "att_stress") -> None:
    """Put an envelope in the attestation index for (APP, env, PROFILE, sha(content))."""
    content = w.v43 if content is None else content
    w.deps.attestations.clear()
    w.deps.attestations[(APP, env, PROFILE, sha(content))] = (att_id, envelope)


def signed(w: World, st: dict[str, Any], signer: LocalSigner | None = None) -> dict[str, Any]:
    return sign_statement(st, signer or w.signer).to_json()


def raw_sign(signer: LocalSigner, data: bytes) -> str:
    return base64.b64encode(signer.sign_digest(hashlib.sha256(data).digest())).decode()


def legit_env(w: World) -> dict[str, Any]:
    return signed(w, statement(w))


def stage2(w: World, *, content: bytes | None = None, version: Any = 43, env: str = "prod",
           strategy: str = "lin20-5m", intent: bool = True, description: str | None = None) -> Allowed:
    """Call Stage 2 directly with a genuine broker-style intent (isolates the extension's own checks)."""
    content = w.v43 if content is None else content
    token, iid = "kat_stress0001", "int_stress01"
    if intent:
        w.deps.intents[iid] = {"intent_id": iid, "app": APP, "env": env, "profile": PROFILE, "version": version,
                               "sha256": sha(content), "strategy_id": strategy, "action_token": token,
                               "consumed": False}
    return enforce({"Application": {"Id": APP}, "Environment": {"Id": env}, "ConfigurationProfile": {"Id": PROFILE},
                    "ConfigurationVersion": version, "Content": base64.b64encode(content).decode(),
                    "Description": description if description is not None else f"kasauti action={token} intent={iid}",
                    "DeploymentNumber": 1}, w.deps)


def n_deployments(w: World, env: str = "prod") -> int:
    return len(w.appconfig.deployments.get((APP, env), []))  # not list_deployments: cases break that


def attempt(fn: Callable[[], Any], w: World | None = None, env: str = "prod") -> tuple[str, str]:
    before = n_deployments(w, env) if w is not None else 0
    try:
        r = fn()
    except REFUSALS as exc:
        if w is not None and n_deployments(w, env) > before:
            return "ALLOW", f"refused, yet a deployment landed: {exc}"
        return "REFUSE", str(exc)
    except Exception as exc:  # noqa: BLE001 - this is what we are hunting for
        return "CRASH", f"{type(exc).__name__}: {exc}"
    if isinstance(r, Allowed):
        return "ALLOW", f"Stage 2 allowed (attestation {r.attestation_id}, strategy {r.strategy_id})"
    if w is not None:
        landed = n_deployments(w, env) - before
        state = getattr(r, "state", r)
        if landed > 0:
            return "ALLOW", f"{landed} deployment(s) landed; action {state}"
        return "REFUSE", f"nothing deployed; action {state}"
    return "ALLOW", repr(r)


def both(setup: Callable[[World], None], **deploy_kw: Any) -> Callable[[], tuple[str, str]]:
    """Run an attack through the broker AND directly against Stage 2, each in its own world.

    ALLOW if either layer lets it through; CRASH if either crashes."""
    def run() -> tuple[str, str]:
        wb = build_world()
        setup(wb)
        content = deploy_kw.get("content", wb.v43)
        if callable(content):
            content = content(wb)
        version = deploy_kw.get("version", 43)
        env = deploy_kw.get("env", "prod")
        strategy = deploy_kw.get("strategy", "lin20-5m")
        gb, db = attempt(lambda: wb.broker.deploy(app=APP, env=env, profile=PROFILE, version=version,
                                                  content=content, strategy_id=strategy,
                                                  deployer="role/risk-owner"), wb, env)
        ws = build_world()
        setup(ws)
        c2 = deploy_kw.get("content", ws.v43)
        if callable(c2):
            c2 = c2(ws)
        gs, ds = attempt(lambda: stage2(ws, content=c2, version=version, env=env, strategy=strategy))
        for g in ("CRASH", "ALLOW"):
            if g in (gb, gs):
                return g, f"broker: {gb} ({db}) | stage2: {gs} ({ds})"
        return "REFUSE", f"broker: {db} | stage2: {ds}"
    return run


def mutate_env(fn: Callable[[World, dict[str, Any]], Any]) -> Callable[[World], None]:
    """Setup that takes the legit envelope JSON, lets fn mutate it, and re-indexes it."""
    def setup(w: World) -> None:
        e = legit_env(w)
        out = fn(w, e)
        index(w, e if out is None else out)
    return setup


def resign(fn: Callable[[World, dict[str, Any]], Any]) -> Callable[[World], None]:
    """Setup that has the TRUSTED signer sign a statement fn produced (or mutated)."""
    def setup(w: World) -> None:
        st = statement(w)
        out = fn(w, st)
        index(w, signed(w, st if out is None else out))
    return setup


def plain(setup: Callable[[World], None] | None = None, *, version: Any = 43, env: str = "prod",
          strategy: str = "lin20-5m", content: Callable[[World], bytes] | None = None,
          check: Callable[[World], str | None] | None = None) -> Callable[[], tuple[str, str]]:
    """Broker-only run (for broker/intent/positive cases). `check` returns an invariant violation or None."""
    def run() -> tuple[str, str]:
        w = build_world()
        if setup:
            setup(w)
        c = content(w) if content else w.v43
        got, detail = attempt(lambda: w.broker.deploy(app=APP, env=env, profile=PROFILE, version=version, content=c,
                                                      strategy_id=strategy, deployer="role/risk-owner"), w, env)
        if check:
            bad = check(w)
            if bad:
                return got, f"INVARIANT: {bad} | {detail}"
        return got, detail
    return run


def custom(fn: Callable[[World], tuple[str, str]]) -> Callable[[], tuple[str, str]]:
    return lambda: fn(build_world())


def one_deployment(w: World) -> str | None:
    n = n_deployments(w)
    return None if n == 1 else f"expected exactly 1 deployment, found {n}"


# ---- envelope / signature ------------------------------------------------------------------------

def _flip_payload(w, e):
    p = bytearray(base64.b64decode(e["payload"]))
    i = p.index(b'"verificationResult"')  # flip a bit inside the signed statement
    p[i + 3] ^= 0x01
    e["payload"] = base64.b64encode(bytes(p)).decode()


def _flip_sig(w, e):
    s = bytearray(base64.b64decode(e["signatures"][0]["sig"]))
    s[-1] ^= 0x01
    e["signatures"][0]["sig"] = base64.b64encode(bytes(s)).decode()


def _truncate_sig(w, e):
    s = base64.b64decode(e["signatures"][0]["sig"])
    e["signatures"][0]["sig"] = base64.b64encode(s[: len(s) // 2]).decode()


def _other_key(w, e):
    return signed(w, statement(w), LocalSigner())


def _other_key_pinned_keyid(w, e):
    return signed(w, statement(w), LocalSigner(keyid=w.signer.keyid))


def _wrong_payload_type(w, e):
    e["payloadType"] = "application/json"


def _trusted_sig_other_type(w, e):
    payload = base64.b64decode(e["payload"])
    sig = raw_sign(w.signer, pae("application/json", payload))
    return {"payloadType": "application/json", "payload": e["payload"], "signatures": [{"keyid": "k", "sig": sig}]}


def _sig_over_raw_payload(w, e):
    payload = base64.b64decode(e["payload"])
    e["signatures"] = [{"keyid": w.signer.keyid, "sig": raw_sign(w.signer, payload)}]


def _pae_length_confusion(w, e):
    # signer signed PAE for a *different* split of type/body; attacker re-slices type and payload
    payload = base64.b64decode(e["payload"])
    t = PAYLOAD_TYPE.encode()
    forged = b"DSSEv1 %d %s %d %s" % (len(t) + 2, t + b" 1", len(payload), payload)
    e["signatures"] = [{"keyid": w.signer.keyid, "sig": raw_sign(w.signer, forged)}]


def _non_b64_payload(w, e):
    e["payload"] = "%%%not base64%%%"


def _non_b64_sig(w, e):
    e["signatures"][0]["sig"] = "!!!!"


def _dup_bad_then_good(w, e):
    bad = copy.deepcopy(e["signatures"][0])
    bad["sig"] = base64.b64encode(b"\x30\x06\x02\x01\x01\x02\x01\x01").decode()
    e["signatures"] = [bad, e["signatures"][0]]


def _dup_both_bad(w, e):
    other = signed(w, statement(w), LocalSigner())["signatures"][0]
    _flip_sig(w, e)
    e["signatures"] = [other, e["signatures"][0]]


def _sig_entry_string(w, e):
    e["signatures"] = ["MEUCIQ=="]


def _sigs_null(w, e):
    e["signatures"] = None


def _no_payload_type(w, e):
    del e["payloadType"]


def _env_not_dict(w, e):
    return json.dumps(e)  # stored as a JSON string, never decoded


def _signed_non_json(w, e):
    payload = b"\xff\xfe not json"
    return {"payloadType": PAYLOAD_TYPE, "payload": base64.b64encode(payload).decode(),
            "signatures": [{"keyid": w.signer.keyid, "sig": raw_sign(w.signer, pae(PAYLOAD_TYPE, payload))}]}


def _signed_json_list(w, e):
    payload = canonical([statement(w)])
    return {"payloadType": PAYLOAD_TYPE, "payload": base64.b64encode(payload).decode(),
            "signatures": [{"keyid": w.signer.keyid, "sig": raw_sign(w.signer, pae(PAYLOAD_TYPE, payload))}]}


def _keyid_hint_wrong(w, e):
    e["signatures"][0]["keyid"] = "some-other-key"


def _empty_payload_signed(w, e):
    payload = b""
    return {"payloadType": PAYLOAD_TYPE, "payload": "",
            "signatures": [{"keyid": w.signer.keyid, "sig": raw_sign(w.signer, pae(PAYLOAD_TYPE, payload))}]}


def _v44_content(w: World) -> bytes:
    return w.appconfig.contents[(APP, PROFILE, 44)]


def _v44_indexed_with_v43(w):
    index(w, legit_env(w), content=_v44_content(w))


# ---- statement binding (all signed by the TRUSTED key: the attacker replays real attestations) ---

def _subject_digest(w, st):
    st["subject"][0]["digest"]["sha256"] = "0" * 64


def _subject_app(w, st):
    st["subject"][0]["name"] = f"appconfig://other-app/{PROFILE}/43"


def _subject_profile(w, st):
    st["subject"][0]["name"] = f"appconfig://{APP}/other-profile/43"


def _staging_for_prod(w, st):
    return statement(w, env="staging")


def _env_id_mismatch_name_match(w, st):
    st["predicate"]["environment"] = {"id": "env-staging-id", "name": "prod"}


def _baseline_changed(w, st):
    w.deps.state[(APP, "prod", PROFILE)]["baseline_version"] = 43


def _snapshot_changed(w, st):
    w.deps.state[(APP, "prod", PROFILE)]["snapshot_digest"] = "snap-new"
    st["predicate"]["baseline"]["snapshotDigest"] = "snap-old"


def _verdict(v):
    def f(w, st):
        st["predicate"]["verificationResult"] = v
    return f


def _review_self_approved(w, st):
    st["predicate"].update(verificationResult="REVIEW_REQUIRED", requester="alice",
                           approvals=[{"approver": "alice"}])


def _review_approved(w, st):
    st["predicate"].update(verificationResult="REVIEW_REQUIRED", requester="alice", approvals=[{"approver": "bob"}])


def _review_approvals_garbage(w, st):
    st["predicate"].update(verificationResult="REVIEW_REQUIRED", requester="alice", approvals=["bob"])


def _predicate_type(w, st):
    st["predicateType"] = "https://slsa.dev/provenance/v1"


def _statement_type(w, st):
    st["_type"] = "https://in-toto.io/Statement/v0.1-evil"


def _drop(path):
    def f(w, st):
        node = st
        for k in path[:-1]:
            node = node[k]
        del node[path[-1]]
    return f


def _empty_subject(w, st):
    st["subject"] = []


def _subject_match_not_first(w, st):
    st["subject"].insert(0, {"name": f"appconfig://{APP}/{PROFILE}/99", "digest": {"sha256": "f" * 64}})


def _expires_garbage(w, st):
    st["predicate"]["expiresAt"] = "tomorrow-ish"


def _expired(w, st):
    from datetime import datetime, timedelta, timezone
    return statement(w, now=datetime.now(timezone.utc) - timedelta(days=3))


def _revoked(w, st):
    w.deps.state[(APP, "prod", PROFILE)]["revoked"] = ["att_stress"]


def _policy_changed(w, st):
    w.deps.state[(APP, "prod", PROFILE)]["policy_digest"] = "pd2"


def _policy_state_missing(w, st):
    w.deps.state[(APP, "prod", PROFILE)]["policy_digest"] = None


def _purpose(p):
    def f(w, st):
        st["predicate"]["purpose"] = p
    return f


def _inventory_epoch(w, st):
    w.deps.state[(APP, "prod", PROFILE)]["inventory_epoch"] = 7
    st["predicate"]["inventory"] = {"epoch": 6}


def _no_deployment_block(w, st):
    st["predicate"]["deployment"] = {}


def _predicate_not_dict(w, st):
    st["predicate"] = "PASS"


# ---- broker / intent ----------------------------------------------------------------------------

def _direct_no_intent(w: World):
    return attempt(lambda: w.direct(43), w)


def _intent_other_version(w: World):
    w.deps.intents["i"] = {"intent_id": "i", "app": APP, "env": "prod", "profile": PROFILE, "version": 44,
                           "sha256": sha(_v44_content(w)), "strategy_id": "lin20-5m", "action_token": "kat_x",
                           "consumed": False}
    return attempt(lambda: w.direct(43), w)


def _intent_other_env(w: World):
    w.deps.intents["i"] = {"intent_id": "i", "app": APP, "env": "staging", "profile": PROFILE, "version": 43,
                           "sha256": sha(w.v43), "strategy_id": "lin20-5m", "action_token": "kat_x",
                           "consumed": False}
    return attempt(lambda: w.direct(43), w)


def _replay_consumed(w: World):
    w.deploy(w.v43, 43)
    return attempt(lambda: w.direct(43), w)


def _forged_intent_allatonce(w: World):
    w.deps.intents["f"] = {"intent_id": "f", "app": APP, "env": "prod", "profile": PROFILE, "version": 43,
                           "sha256": sha(w.v43), "strategy_id": "AllAtOnce", "consumed": False}
    return attempt(lambda: w.direct(43, strategy="AllAtOnce"), w)


def _forged_intent_no_token(w: World):
    w.deps.intents["f"] = {"intent_id": "f", "app": APP, "env": "prod", "profile": PROFILE, "version": 43,
                           "sha256": sha(w.v43), "strategy_id": "lin20-5m", "consumed": False}
    return attempt(lambda: w.direct(43), w)


def _race_direct_allatonce(w: World):
    """A direct AllAtOnce StartDeployment lands between the broker writing its intent and submitting."""
    real = w.appconfig.latest_deployment_number
    fired = []

    def hijack(app, env):
        if not fired:
            fired.append(1)
            try:
                w.appconfig.direct_start(app=APP, env="prod", profile=PROFILE, version=43, strategy="AllAtOnce",
                                         description="manual", latest_deployment_number=None)
            except REFUSALS:
                pass
        return real(app, env)

    w.appconfig.latest_deployment_number = hijack
    attempt(lambda: w.deploy(w.v43, 43), w)
    rogue = [d for d in w.appconfig.deployments.get((APP, "prod"), []) if d["DeploymentStrategyId"] == "AllAtOnce"]
    if rogue:
        return "ALLOW", f"rogue AllAtOnce deployment {rogue[0]['DeploymentNumber']} used the broker's intent"
    return "REFUSE", f"no AllAtOnce deployment; deployments: {n_deployments(w)}"


def _lock_held(w: World):
    w.broker.locks[(APP, "prod")] = 99
    return attempt(lambda: w.deploy(w.v43, 43), w)


def _lock_held_deps(w: World):
    """Deps-provided lock (DynamoDB conditional put) refuses: acquire_lock returns None."""
    w.deps.acquire_lock = lambda app, env: None
    w.deps.release_lock = lambda app, env: None
    return attempt(lambda: w.deploy(w.v43, 43), w)


def _stale_latest_number(w: World):
    """Another deployment lands after the broker reads LatestDeploymentNumber: AppConfig's conflict guard."""
    real = w.appconfig.latest_deployment_number

    def stale(app, env):
        n = real(app, env)
        w.appconfig.deployments.setdefault((APP, "prod"), []).append(
            {"DeploymentNumber": n + 1, "Description": "someone else", "State": "COMPLETE",
             "DeploymentStrategyId": "lin20-5m"})
        return n

    w.appconfig.latest_deployment_number = stale
    before = n_deployments(w)
    a = w.deploy(w.v43, 43)
    ours = [d for d in w.appconfig.deployments[(APP, "prod")] if "kasauti action=" in d["Description"]]
    if ours:
        return "ALLOW", f"broker deployment landed on a stale LatestDeploymentNumber (state {a.state})"
    return "REFUSE", f"action {a.state}; {n_deployments(w) - before} foreign deployment(s), none of ours"


def _superseded(w: World):
    def other_lands_then_timeout(**kw):
        w.appconfig.deployments.setdefault((APP, "prod"), []).append(
            {"DeploymentNumber": 1, "Description": "someone else", "State": "COMPLETE", "DeploymentStrategyId": "x"})
        raise TimeoutError("read timed out")

    w.appconfig.start_deployment = other_lands_then_timeout
    got, detail = attempt(lambda: w.deploy(w.v43, 43))
    if got == "CRASH":
        return got, detail
    ours = [d for d in w.appconfig.deployments[(APP, "prod")] if "kasauti action=" in (d["Description"] or "")]
    return ("ALLOW" if ours else "REFUSE"), f"{detail}; ours landed: {bool(ours)}"


def _double_submit(w: World):
    """Two deploys of the same attested version back to back: the second needs its own fresh intent."""
    w.deploy(w.v43, 43)
    intents = list(w.deps.intents.values())
    reused = sum(1 for i in intents if i["consumed"]) != len(intents)
    return attempt(lambda: w.direct(43), w) if not reused else ("ALLOW", "intent left unconsumed")


def _fencing_token_monotonic(w: World):
    """Fencing tokens must strictly increase across lock holders; a reused token would let a stale holder in."""
    t1 = w.broker._lock(APP, "prod")
    w.broker._unlock(APP, "prod")
    t2 = w.broker._lock(APP, "prod")
    try:
        w.broker._lock(APP, "prod")
        return "ALLOW", "second holder got the lock while the first still held it"
    except BrokerRefusal as exc:
        if t2 <= t1:
            return "ALLOW", f"fencing token did not increase ({t1} -> {t2})"
        return "REFUSE", f"tokens {t1} -> {t2}; concurrent holder refused: {exc}"


def _intent_strategy_name_vs_id(w: World):
    """Broker intent says the attested name; a direct deploy reuses it under a case-varied strategy name."""
    w.attest(w.v43, 43)  # unchanged; strategy attested as lin20-5m
    w.deps.intents["f"] = {"intent_id": "f", "app": APP, "env": "prod", "profile": PROFILE, "version": 43,
                           "sha256": sha(w.v43), "strategy_id": "LIN20-5M", "action_token": "kat_f",
                           "consumed": False}
    return attempt(lambda: w.appconfig.direct_start(app=APP, env="prod", profile=PROFILE, version=43,
                                                    strategy="LIN20-5M", description="kasauti action=kat_f intent=f",
                                                    latest_deployment_number=None), w)


def _broker_v44_tampered(w: World):
    return attempt(lambda: w.deploy(_v44_content(w), 44), w)


def _direct_v44_tampered(w: World):
    return attempt(lambda: w.direct(44), w)


def _version_swap_same_content(w: World):
    """Publish v43's exact bytes again as v45 and deploy v45 with v43's attestation."""
    w.appconfig.contents[(APP, PROFILE, 45)] = w.v43
    return attempt(lambda: w.deploy(w.v43, 45), w)


def _event_version_swap(w: World):
    """Stage 2 sees the attested bytes but an event claiming another version number."""
    return attempt(lambda: stage2(w, version=45))


def _description_spoofs_other_token(w: World):
    """Direct deploy copies a Description shape but not the real token of the pending intent."""
    w.deps.intents["i"] = {"intent_id": "i", "app": APP, "env": "prod", "profile": PROFILE, "version": 43,
                           "sha256": sha(w.v43), "strategy_id": "lin20-5m", "action_token": "kat_real",
                           "consumed": False}
    return attempt(lambda: w.appconfig.direct_start(app=APP, env="prod", profile=PROFILE, version=43,
                                                    strategy="lin20-5m", description="kasauti action=kat_guess intent=i",
                                                    latest_deployment_number=None), w)


# ---- index / storage ----------------------------------------------------------------------------

def _att_id_other_run(w):
    """Index points at a genuine attestation from an older run (baseline 41)."""
    index(w, signed(w, statement(w, baseline=41)), att_id="att_oldrun")


def _revoked_reindexed(w):
    """A revoked attestation is re-indexed under a fresh id to dodge the revocation list."""
    env = signed(w, statement(w, evidence={"run": "r1"}))
    w.deps.state[(APP, "prod", PROFILE)]["revoked"] = ["att_r1"]
    index(w, env, att_id="att_fresh_id")


def _missing_object(w):
    index(w, None)


def _corrupted_json(w):
    index(w, '{"payloadType": "application/vnd.in-toto+json", "payload": ')


def _index_tuple_garbage(w):
    w.deps.attestations.clear()
    w.deps.attestations[(APP, "prod", PROFILE, sha(w.v43))] = "att_only_no_envelope"


def _state_row_missing(w):
    del w.deps.state[(APP, "prod", PROFILE)]


def _payload_b64_wrapped_json(w):
    """Envelope payload is base64 of base64 (double-encoded by a buggy writer)."""
    e = legit_env(w)
    e["payload"] = base64.b64encode(e["payload"].encode()).decode()
    index(w, e)


# ---- fail-closed --------------------------------------------------------------------------------

class Boom(Exception):
    pass


def _raise(name):
    def f(*a, **k):
        raise Boom(f"{name}: InternalServerError (injected)")
    return f


def _deps_raises(method):
    def setup(w):
        setattr(w.deps, method, _raise(f"DynamoDB {method}"))
    return setup


def _kms_key_fetch_fails(w):
    class KeyFetch:
        def __get__(self, obj, typ=None):
            raise Boom("KMS GetPublicKey: ThrottlingException (injected)")

        def __set__(self, obj, value):  # a data descriptor, so it wins over the instance attribute
            pass

    cls = type("FailingKeyDeps", (type(w.deps),), {"public_key": KeyFetch()})
    w.deps.__class__ = cls


def _public_key_none(w):
    w.deps.public_key = None


def _public_key_wrong_type(w):
    w.deps.public_key = ec.generate_private_key(ec.SECP256R1()).public_key()  # a different pinned key


def _appconfig_raises(method):
    def setup(w):
        setattr(w.appconfig, method, _raise(f"AppConfig {method}"))
    return setup


def _access_denied(w: World):
    class AccessDeniedException(Exception):
        pass

    def deny(**kw):
        raise AccessDeniedException("not authorized to perform appconfig:StartDeployment")

    w.appconfig.start_deployment = deny
    return attempt(lambda: w.deploy(w.v43, 43), w)


def _reconcile_list_fails(w: World):
    w.appconfig.faults = ["timeout_before"]
    w.appconfig.list_deployments = _raise("AppConfig ListDeployments")
    return attempt(lambda: w.deploy(w.v43, 43), w)


def _conflict_exception(w: World):
    def conflict(**kw):
        raise ConflictException("LatestDeploymentNumber is stale")

    w.appconfig.start_deployment = conflict
    return attempt(lambda: w.deploy(w.v43, 43), w)


# ---- positive controls --------------------------------------------------------------------------

def _staging_allatonce(w):
    w.attest(w.v43, 43, env="staging", env_name="staging", strategy="AllAtOnce")


def _rollback_allatonce(w):
    index(w, signed(w, statement(w, purpose="rollback", strategy="AllAtOnce")))


def _allatonce_deploy_prod(w):
    index(w, signed(w, statement(w, purpose="deploy", strategy="AllAtOnce")))


def _string_version(w: World):
    w.appconfig.contents[(APP, PROFILE, "43")] = w.v43
    return attempt(lambda: w.deploy(w.v43, "43"), w)


def _after_refusal_lock_free(w: World):
    try:
        w.deploy(w.v43, 43, strategy="AllAtOnce")
    except BrokerRefusal:
        pass
    real = w.appconfig.latest_deployment_number
    w.appconfig.latest_deployment_number = _raise("AppConfig ListDeployments")  # fails while the lock is held
    try:
        w.deploy(w.v43, 43)
    except Exception:  # noqa: BLE001 - any failure; the point is what happens next
        pass
    w.appconfig.latest_deployment_number = real
    return attempt(lambda: w.deploy(w.v43, 43), w)


def _stage2_alone_ok(w: World):
    return attempt(lambda: stage2(w))


def _timeout_after(w):
    w.appconfig.faults = ["timeout_after"]


def _timeout_before(w):
    w.appconfig.faults = ["timeout_before"]


# ---- registry -----------------------------------------------------------------------------------

def _specs() -> list[tuple[str, str, str, Callable[[], tuple[str, str]]]]:
    E, S, B, X, F, P = ("envelope", "statement", "broker", "index", "fail-closed", "positive")
    R, A = "REFUSE", "ALLOW"
    return [
        # envelope / signature
        (E, "bit flip inside the signed payload", R, both(mutate_env(_flip_payload))),
        (E, "bit flip in the DER signature", R, both(mutate_env(_flip_sig))),
        (E, "signature truncated to half its length", R, both(mutate_env(_truncate_sig))),
        (E, "empty signature string", R, both(mutate_env(lambda w, e: e["signatures"][0].update(sig="")))),
        (E, "empty signatures list", R, both(mutate_env(lambda w, e: e.update(signatures=[])))),
        (E, "statement signed by an attacker key", R, both(mutate_env(_other_key))),
        (E, "attacker key that claims the pinned keyid", R, both(mutate_env(_other_key_pinned_keyid))),
        (E, "payloadType rewritten (signature over original PAE)", R, both(mutate_env(_wrong_payload_type))),
        (E, "trusted signature over PAE with a different payloadType", R, both(mutate_env(_trusted_sig_other_type))),
        (E, "trusted signature over the raw payload, not PAE", R, both(mutate_env(_sig_over_raw_payload))),
        (E, "PAE length-prefix confusion (type/body re-sliced)", R, both(mutate_env(_pae_length_confusion))),
        (E, "payload is not base64", R, both(mutate_env(_non_b64_payload))),
        (E, "signature is not base64", R, both(mutate_env(_non_b64_sig))),
        (E, "two signatures, both bad (attacker key + flipped)", R, both(mutate_env(_dup_both_bad))),
        (E, "signature entry is a bare string, not an object", R, both(mutate_env(_sig_entry_string))),
        (E, "signatures field is null", R, both(mutate_env(_sigs_null))),
        (E, "payloadType key missing", R, both(mutate_env(_no_payload_type))),
        (E, "trusted signature over a non-JSON payload", R, both(mutate_env(_signed_non_json))),
        (E, "trusted signature over a JSON list payload", R, both(mutate_env(_signed_json_list))),
        (E, "trusted signature over an empty payload", R, both(mutate_env(_empty_payload_signed))),
        (E, "valid v43 envelope indexed for v44's content", R, both(_v44_indexed_with_v43, content=_v44_content,
                                                                    version=44)),
        (E, "one bad signature then the genuine one (DSSE any-of)", A, both(mutate_env(_dup_bad_then_good))),
        (E, "genuine signature, unknown keyid hint (keyid is unauthenticated)", A,
         both(mutate_env(_keyid_hint_wrong))),
        # statement binding
        (S, "subject digest does not match the content", R, both(resign(_subject_digest))),
        (S, "subject names another app", R, both(resign(_subject_app))),
        (S, "subject names another profile", R, both(resign(_subject_profile))),
        (S, "staging attestation used for prod", R, both(resign(_staging_for_prod))),
        (S, "environment id differs though its name says prod", R, both(resign(_env_id_mismatch_name_match))),
        (S, "baseline deployed version changed since verification", R, both(resign(_baseline_changed))),
        (S, "baseline snapshot digest changed since verification", R, both(resign(_snapshot_changed))),
        (S, "verdict BLOCKED", R, both(resign(_verdict("BLOCKED")))),
        (S, "verdict INCONCLUSIVE", R, both(resign(_verdict("INCONCLUSIVE")))),
        (S, "verdict REVIEW_REQUIRED with no approval", R, both(resign(_verdict("REVIEW_REQUIRED")))),
        (S, "verdict REVIEW_REQUIRED self-approved by the requester", R, both(resign(_review_self_approved))),
        (S, "verdict REVIEW_REQUIRED with non-object approvals", R, both(resign(_review_approvals_garbage))),
        (S, "verdict lowercase 'pass'", R, both(resign(_verdict("pass")))),
        (S, "wrong predicateType (SLSA provenance)", R, both(resign(_predicate_type))),
        (S, "wrong statement _type", R, both(resign(_statement_type))),
        (S, "predicate missing", R, both(resign(_drop(["predicate"])))),
        (S, "subject missing", R, both(resign(_drop(["subject"])))),
        (S, "subject list empty", R, both(resign(_empty_subject))),
        (S, "matching subject hidden behind a foreign first subject", R, both(resign(_subject_match_not_first))),
        (S, "expiresAt missing", R, both(resign(_drop(["predicate", "expiresAt"])))),
        (S, "expiresAt not a timestamp", R, both(resign(_expires_garbage))),
        (S, "attestation expired", R, both(resign(_expired))),
        (S, "attestation id revoked", R, both(resign(_revoked))),
        (S, "policy digest changed since verification", R, both(resign(_policy_changed))),
        (S, "policy digest missing from current state", R, both(resign(_policy_state_missing))),
        (S, "purpose 'explore' cannot deploy", R, both(resign(_purpose("explore")))),
        (S, "purpose missing", R, both(resign(_drop(["predicate", "purpose"])))),
        (S, "inventory epoch changed (Stage 2 check 6)", R, both(resign(_inventory_epoch))),
        (S, "deployment block (attested strategy) missing", R, both(resign(_no_deployment_block))),
        (S, "predicate is a string, not an object", R, both(resign(_predicate_not_dict))),
        (S, "attested AllAtOnce for a normal prod deploy (env policy)", R,
         plain(_allatonce_deploy_prod, strategy="AllAtOnce")),
        # broker / intent
        (B, "direct StartDeployment with no broker intent", R, custom(_direct_no_intent)),
        (B, "direct deploy with an intent for another version", R, custom(_intent_other_version)),
        (B, "direct deploy with an intent for another environment", R, custom(_intent_other_env)),
        (B, "replay: consumed intent reused by a direct deploy", R, custom(_replay_consumed)),
        (B, "a second deploy cannot reuse the first deploy's intent", R, custom(_double_submit)),
        (B, "broker asked for unattested AllAtOnce", R, plain(strategy="AllAtOnce")),
        (B, "strategy name case trick 'LIN20-5M'", R, plain(strategy="LIN20-5M")),
        (B, "strategy name with trailing space", R, plain(strategy="lin20-5m ")),
        (B, "attested strategy edited after verification", R,
         plain(lambda w: setattr(w.appconfig, "strategies",
                                 dict(STRATEGIES, **{"lin20-5m": dict(STRATEGIES["lin20-5m"], FinalBakeTimeInMinutes=0)})))),
        (B, "forged AllAtOnce intent + direct deploy", R, custom(_forged_intent_allatonce)),
        (B, "forged intent without an action token + direct deploy", R, custom(_forged_intent_no_token)),
        (B, "intent and deploy under a case-varied strategy id", R, custom(_intent_strategy_name_vs_id)),
        (B, "direct deploy guesses the Description token shape", R, custom(_description_spoofs_other_token)),
        (B, "race: direct AllAtOnce deploy steals the broker's pending intent", R, custom(_race_direct_allatonce)),
        (B, "environment lock held by another action (broker lock)", R, custom(_lock_held)),
        (B, "environment lock held by another action (deps lock)", R, custom(_lock_held_deps)),
        (B, "fencing tokens increase and concurrent holders are refused", R, custom(_fencing_token_monotonic)),
        (B, "stale LatestDeploymentNumber: another deployment landed first", R, custom(_stale_latest_number)),
        (B, "ambiguous response while another deployment landed (superseded)", R, custom(_superseded)),
        (B, "tampered v44 through the broker", R, custom(_broker_v44_tampered)),
        (B, "tampered v44 direct StartDeployment", R, custom(_direct_v44_tampered)),
        (B, "same bytes republished as v45, deployed with v43's attestation", R, custom(_version_swap_same_content)),
        (B, "Stage 2 event claims another version for the attested bytes", R, custom(_event_version_swap)),
        # index / storage
        (X, "forged index entry: v44 sha points at v43's attestation", R,
         both(_v44_indexed_with_v43, content=_v44_content, version=44)),
        (X, "index points at a genuine attestation from another run", R, both(_att_id_other_run)),
        (X, "revoked attestation re-indexed under a fresh id", R, both(_revoked_reindexed)),
        (X, "index entry with a missing attestation object", R, both(_missing_object)),
        (X, "index entry with corrupted envelope JSON", R, both(_corrupted_json)),
        (X, "index entry is a bare id, not (id, envelope)", R, both(_index_tuple_garbage)),
        (X, "environment state row missing", R, both(_state_row_missing)),
        (X, "payload double base64-encoded by a buggy writer", R, both(_payload_b64_wrapped_json)),
        # fail-closed
        (F, "DynamoDB error on attestation lookup", R, both(_deps_raises("find_attestation"))),
        (F, "DynamoDB error on state read", R, both(_deps_raises("current_state"))),
        (F, "DynamoDB error on intent consume", R, both(_deps_raises("consume_intent"))),
        (F, "env policy lookup error", R, both(_deps_raises("strategy_allowed"))),
        (F, "KMS public key fetch error", R, both(_kms_key_fetch_fails)),
        (F, "pinned public key missing (None)", R, both(_public_key_none)),
        (F, "pinned public key is a different key", R, both(_public_key_wrong_type)),
        (F, "AppConfig GetDeploymentStrategy error in the broker", R, plain(_appconfig_raises("get_strategy"))),
        (F, "AppConfig ListDeployments/latest number error in the broker", R,
         plain(_appconfig_raises("latest_deployment_number"))),
        (F, "AppConfig AccessDenied on StartDeployment", R, custom(_access_denied)),
        (F, "AppConfig ConflictException on StartDeployment", R, custom(_conflict_exception)),
        (F, "timeout, then reconciliation itself errors", R, custom(_reconcile_list_fails)),
        # positive controls
        (P, "legitimate repaired v43 through the broker", A, plain(check=one_deployment)),
        (P, "legitimate staging deploy with AllAtOnce (allowed in staging)", A,
         plain(_staging_allatonce, env="staging", strategy="AllAtOnce")),
        (P, "REVIEW_REQUIRED with an independent approver", A, both(resign(_review_approved))),
        (P, "rollback with AllAtOnce in prod (rollback-only strategy)", A,
         plain(_rollback_allatonce, strategy="AllAtOnce")),
        (P, "Stage 2 alone with a genuine broker intent and token", A, custom(_stage2_alone_ok)),
        (P, "timeout after accept: reconciled, exactly one deployment", A, plain(_timeout_after, check=one_deployment)),
        (P, "timeout before reaching AppConfig: one retry, one deployment", A,
         plain(_timeout_before, check=one_deployment)),
        (P, "AWS-style string version '43'", A, custom(_string_version)),
        (P, "after refused and failed attempts the lock is free again", A, custom(_after_refusal_lock_free)),
    ]


def cases() -> list[dict[str, Any]]:
    return [{"id": f"G-{i:02d}", "family": fam, "attack": attack, "expected": exp, "run": fn}
            for i, (fam, attack, exp, fn) in enumerate(_specs(), 1)]


def run() -> list[dict[str, Any]]:
    out = []
    for c in cases():
        try:
            got, detail = c["run"]()
        except Exception as exc:  # noqa: BLE001 - harness-level crash
            got, detail = "CRASH", f"{type(exc).__name__}: {exc}"
        hit = got == c["expected"] and not detail.startswith("INVARIANT")
        out.append({"id": c["id"], "family": c["family"], "attack": c["attack"], "expected": c["expected"],
                    "got": got, "hit": hit, "detail": detail})
    return out


def main() -> int:
    results = run()
    print(f"{'id':<5} {'family':<11} {'exp':<6} {'got':<6} {'hit':<4} attack")
    for r in results:
        print(f"{r['id']:<5} {r['family']:<11} {r['expected']:<6} {r['got']:<6} {'ok' if r['hit'] else 'MISS':<4} "
              f"{r['attack']}")
        if not r["hit"]:
            print(f"      -> {r['detail']}")
    fams: dict[str, list[int]] = {}
    for r in results:
        fams.setdefault(r["family"], [0, 0])
        fams[r["family"]][0] += r["hit"]
        fams[r["family"]][1] += 1
    print()
    for f, (h, n) in fams.items():
        print(f"  {f:<11} {h}/{n}")
    hits = sum(r["hit"] for r in results)
    crashes = sum(r["got"] == "CRASH" for r in results)
    bad_allows = sum(r["got"] == "ALLOW" and r["expected"] == "REFUSE" for r in results)
    print(f"\n{hits}/{len(results)} cases hit; {bad_allows} wrong ALLOW, {crashes} CRASH")
    return 0 if hits == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
