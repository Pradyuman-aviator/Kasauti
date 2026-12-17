"""Local dev server for the judge playground: `python -m kasauti.playground.dev [--port 8787]`.

Binds to 127.0.0.1 only. Serves the static dashboard from `web/dist/` at `/` and the
playground API at `/api/playground/{presets,verify,deploy,scope}` through the
same `lambda_handler` the Function URL uses, so the browser talks to one
origin and no CORS setup is needed. A random session secret is generated per
run unless KASAUTI_PLAYGROUND_SECRET is set. Uses the in-memory limits store.
"""

from __future__ import annotations

import argparse
import mimetypes
import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from kasauti.playground import service
from kasauti.playground.handler import lambda_handler
from kasauti.playground.site import STATIC_ROOT, WEB

STATIC = STATIC_ROOT if (STATIC_ROOT / "index.html").is_file() else WEB / "public"
API = "/api/playground"


class Handler(BaseHTTPRequestHandler):
    server_version = "KasautiPlayground/0.1"

    def _api(self, method: str) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length > service.MAX_BODY_BYTES:
            self._send(400, {"Content-Type": "application/json"},
                       b'{"error": "Request is larger than 65,536 bytes"}')
            return
        body = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        event = {
            "rawPath": self.path.split("?", 1)[0], "body": body, "isBase64Encoded": False,
            "headers": {k.lower(): v for k, v in self.headers.items()},
            "requestContext": {"http": {"method": method, "path": self.path}},
        }
        res = lambda_handler(event)
        headers = dict(res.get("headers") or {})
        # local http: drop Secure / SameSite=None so the browser keeps the cookie on 127.0.0.1
        cookies = [c.replace("; Secure", "").replace("SameSite=None", "SameSite=Strict")
                   for c in res.get("cookies") or []]
        self._send(res["statusCode"], headers, (res.get("body") or "").encode(), cookies)

    def _static(self) -> None:
        path = self.path.split("?", 1)[0]
        rel = path.lstrip("/") or "index.html"
        target = (STATIC / rel).resolve()
        if target.is_dir() and STATIC.resolve() in [target, *target.parents]:
            if not path.endswith("/"):          # /playground -> /playground/ so relative assets resolve
                location = "/" + target.relative_to(STATIC.resolve()).as_posix() + "/"   # never "//host"
                self._send(301, {"Location": location.replace("//", "/") + self.path[len(path):],
                                 "Content-Type": "text/plain"}, b"")
                return
            target = target / "index.html"
        if STATIC.resolve() not in target.parents or not target.is_file():
            self._send(404, {"Content-Type": "text/plain"}, b"not found")
            return
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self._send(200, {"Content-Type": ctype}, target.read_bytes())

    def _send(self, status: int, headers: dict[str, str], body: bytes, cookies: list[str] | None = None) -> None:
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        for c in cookies or []:
            self.send_header("Set-Cookie", c)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        if self.path.startswith(API):
            self._api("GET")
        else:
            self._static()

    def do_POST(self) -> None:  # noqa: N802
        if self.path.startswith(API):
            self._api("POST")
        else:
            self._send(405, {"Content-Type": "text/plain"}, b"POST only under " + API.encode())

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"  {self.address_string()} {fmt % args}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Kasauti judge playground, local dev server (127.0.0.1 only)")
    ap.add_argument("--port", type=int, default=8787)
    args = ap.parse_args(argv)
    os.environ.setdefault("KASAUTI_PLAYGROUND_SECRET", secrets.token_hex(32))
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Kasauti playground (SIMULATED payments) on http://127.0.0.1:{args.port}/  API: {API}/presets")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
