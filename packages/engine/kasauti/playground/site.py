"""Public site Lambda: the dashboard, the playground page and the playground API on one HTTPS origin.

Used when CloudFront isn't available (new AWS accounts must be verified before
they can create CloudFront distributions). The Function URL serves:
  /api/playground/*  -> the playground API (kasauti.playground.handler)
  everything else    -> static files bundled from web/ (index.html for "/" and directories)
One origin means the session cookie and rate limits work without CORS.
"""

from __future__ import annotations

import base64
import hashlib
import mimetypes
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from kasauti.paths import web_root
from kasauti.playground.handler import lambda_handler as api_handler

WEB = web_root()
API = "/api/playground"
TEXT = ("text/", "application/javascript", "application/json", "image/svg+xml")
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                               "frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000",
}


class _InlineScriptHashes(HTMLParser):
    """Authorize only the inline script bodies in exported, trusted HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.scripts: list[str] = []
        self.source: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script" and "src" not in dict(attrs):
            self.source = ""

    def handle_data(self, data: str) -> None:
        if self.source is not None:
            self.source += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self.source is not None:
            if self.source:
                digest = hashlib.sha256(self.source.encode()).digest()
                self.scripts.append("'sha256-" + base64.b64encode(digest).decode() + "'")
            self.source = None


def _static(path: str, root: Path | None = None) -> dict[str, Any]:
    root = root or WEB
    rel = path.lstrip("/")
    target = (root / rel).resolve() if rel else root.resolve()
    base = root.resolve()
    if target != base and base not in target.parents:
        return _plain(404, "not found")
    if target.is_dir():
        target = target / "index.html"
    status = 200
    if not target.is_file():
        if not (base / "_next").is_dir() or not (base / "404.html").is_file():
            return _plain(404, "not found")
        target = base / "404.html"
        status = 404
    ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    data = target.read_bytes()
    headers = {"Content-Type": ctype, "Cache-Control": "public, max-age=60", **SECURITY_HEADERS}
    if ctype.startswith(TEXT):
        body = data.decode("utf-8")
        if ctype == "text/html" and (base / "_next").is_dir():
            parser = _InlineScriptHashes()
            parser.feed(body)
            if parser.scripts:
                hashes = " ".join(dict.fromkeys(parser.scripts))
                headers["Content-Security-Policy"] += "; script-src 'self' " + hashes
        return {"statusCode": status, "headers": headers, "body": body, "isBase64Encoded": False}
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
    return _static(path)
