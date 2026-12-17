"""Public site Lambda: the dashboard, the playground page and the playground API on one HTTPS origin.

Used when CloudFront isn't available (new AWS accounts must be verified before
they can create CloudFront distributions). The Function URL serves:
  /api/playground/*  -> the playground API (kasauti.playground.handler)
  everything else    -> static files bundled from web/ (index.html for "/" and directories)
One origin means the session cookie and rate limits work without CORS.
"""

from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from typing import Any

from kasauti.playground.handler import lambda_handler as api_handler

WEB = Path(__file__).resolve().parents[2] / "web"
STATIC_ROOT = WEB / "dist" if (WEB / "package.json").is_file() else WEB
API = "/api/playground"
TEXT = ("text/", "application/javascript", "application/json", "image/svg+xml")
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                               "frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000",
}


def _static(path: str, root: Path) -> dict[str, Any]:
    rel = path.lstrip("/")
    target = (root / rel).resolve() if rel else root.resolve()
    base = root.resolve()
    if target != base and base not in target.parents:
        return _plain(404, "not found")
    if target.is_dir():
        if path in ("/playground", "/verify"):
            return {"statusCode": 308, "headers": {"Location": path + "/", **SECURITY_HEADERS}, "body": ""}
        target = target / "index.html"
    if not target.is_file():
        return _plain(404, "not found")
    ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    data = target.read_bytes()
    headers = {"Content-Type": ctype, "Cache-Control": "public, max-age=60", **SECURITY_HEADERS}
    if ctype.startswith(TEXT):
        return {"statusCode": 200, "headers": headers, "body": data.decode("utf-8"), "isBase64Encoded": False}
    return {"statusCode": 200, "headers": headers, "body": base64.b64encode(data).decode(), "isBase64Encoded": True}


def _plain(status: int, text: str) -> dict[str, Any]:
    return {"statusCode": status, "headers": {"Content-Type": "text/plain", **SECURITY_HEADERS}, "body": text}


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    http = (event.get("requestContext") or {}).get("http") or {}
    path = event.get("rawPath") or http.get("path") or "/"
    method = (http.get("method") or "GET").upper()
    if path == API or path.startswith(API + "/"):
        return api_handler(event, context)
    if method not in ("GET", "HEAD"):
        return _plain(405, "method not allowed")
    response = _static(path, STATIC_ROOT)
    if method == "HEAD":
        response.update(body="", isBase64Encoded=False)
    return response
