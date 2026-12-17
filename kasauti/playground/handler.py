"""Lambda Function URL handler for the judge playground (§13.1).

Routes: `GET /presets`, `POST /verify`, `POST /deploy`, `POST /scope` (a body
`{"action": ...}` on `POST /` works too). Every response is JSON.

Environment:
  KASAUTI_PLAYGROUND_ORIGIN    the dashboard origin allowed by CORS (exact match; no wildcard)
  KASAUTI_PLAYGROUND_SECRET    HMAC key for the anonymous session cookie (required)
  KASAUTI_PLAYGROUND_DISABLED  1 = kill switch, every request gets 503
  KASAUTI_PLAYGROUND_DAILY_CAP global verifications per UTC day (default 500)
  KASAUTI_PLAYGROUND_KMS_KEY_ID the playground's own signing key (separate from production's)
  KASAUTI_TABLE                DynamoDB table for the rate-limit buckets (memory store if unset)

The session id is anonymous: random bytes in a cookie signed with HMAC-SHA256,
so a judge cannot pick another session's bucket. Clearing cookies gets a new
bucket, which is why the global daily cap and reserved concurrency exist too.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
from typing import Any

from kasauti.playground import service
from kasauti.playground.limits import DynamoStore, Limits, MemoryStore

COOKIE = "kpg_session"
COOKIE_MAX_AGE = 7 * 24 * 3600
_limits: Limits | None = None


def limits() -> Limits:
    global _limits
    if _limits is None:
        _limits = Limits(DynamoStore() if os.environ.get("KASAUTI_TABLE") else MemoryStore())
    return _limits


def _sign(sid: str, secret: bytes) -> str:
    return hmac.new(secret, sid.encode(), hashlib.sha256).hexdigest()[:32]


def session_from_cookies(cookies: list[str], secret: bytes) -> str | None:
    for c in cookies:
        for part in c.split(";"):
            name, _, value = part.strip().partition("=")
            if name != COOKIE or "." not in value:
                continue
            sid, _, mac = value.partition(".")
            if sid and len(sid) <= 64 and hmac.compare_digest(mac, _sign(sid, secret)):
                return sid
    return None


def new_session(secret: bytes) -> tuple[str, str]:
    sid = secrets.token_urlsafe(12)
    cookie = (f"{COOKIE}={sid}.{_sign(sid, secret)}; Max-Age={COOKIE_MAX_AGE}; Path=/; HttpOnly; Secure; "
              f"SameSite=None")
    return sid, cookie


def _cookies(event: dict[str, Any]) -> list[str]:
    cookies = list(event.get("cookies") or [])
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    if headers.get("cookie"):
        cookies.append(headers["cookie"])
    return cookies


def cors_headers(request_origin: str | None) -> dict[str, str]:
    allowed = os.environ.get("KASAUTI_PLAYGROUND_ORIGIN", "").strip()
    h = {"Vary": "Origin"}
    if allowed and request_origin == allowed:
        h.update({"Access-Control-Allow-Origin": allowed, "Access-Control-Allow-Credentials": "true",
                  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                  "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Max-Age": "600"})
    return h


def _response(status: int, body: dict[str, Any], headers: dict[str, str],
              cookies: list[str] | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff", **headers},
        "body": json.dumps(body, default=str),
    }
    if cookies:
        out["cookies"] = cookies
    return out


def _action_from_path(path: str) -> str | None:
    last = path.rstrip("/").rsplit("/", 1)[-1]
    return last if last in ("presets", "verify", "deploy", "scope") else None


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    http = (event.get("requestContext") or {}).get("http") or {}
    method = (http.get("method") or event.get("httpMethod") or "GET").upper()
    path = event.get("rawPath") or http.get("path") or "/"
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    cors = cors_headers(headers.get("origin"))

    if method == "OPTIONS":
        return {"statusCode": 204, "headers": cors, "body": ""}
    secret = os.environ.get("KASAUTI_PLAYGROUND_SECRET", "").encode()
    if len(secret) < 16:
        return _response(503, {"error": "The playground is not configured (session secret missing)."}, cors)

    lim = limits()
    set_cookie: list[str] = []
    sid = session_from_cookies(_cookies(event), secret)
    if sid is None:
        sid, cookie = new_session(secret)
        set_cookie.append(cookie)

    action = _action_from_path(path)
    if method == "GET":
        if action not in (None, "presets"):
            return _response(405, {"error": f"use POST for /{action}"}, cors, set_cookie)
        res = service.handle({"action": "presets"}, session=sid, limits=lim)
    elif method == "POST":
        ctype = headers.get("content-type", "application/json").split(";")[0].strip().lower()
        if ctype != "application/json":
            return _response(415, {"error": "Send the body as application/json"}, cors, set_cookie)
        raw = event.get("body") or ""
        if event.get("isBase64Encoded"):
            if len(raw) > service.MAX_BODY_BYTES * 4 // 3 + 4:
                return _response(400, {"error": f"Request is larger than {service.MAX_BODY_BYTES:,} bytes"},
                                 cors, set_cookie)
            try:
                raw = base64.b64decode(raw, validate=True)
            except ValueError:
                return _response(400, {"error": "Body is not valid base64"}, cors, set_cookie)
        res = service.handle(raw, session=sid, limits=lim, action=action)
    else:
        return _response(405, {"error": "Use GET or POST"}, cors, set_cookie)
    extra = {"Retry-After": str(res["body"]["retry_after"])} if "retry_after" in res["body"] else {}
    return _response(res["status"], res["body"], {**cors, **extra}, set_cookie)
