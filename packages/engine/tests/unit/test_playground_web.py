"""Judge playground web page (web/playground): static files are safe and the dev server serves them."""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from kasauti.paths import WEB_APP

ROOT = Path(__file__).resolve().parents[2]
PAGE = WEB_APP / "app" / "(dashboard)" / "playground"
FEATURE = WEB_APP / "dashboard" / "features" / "playground"
CONFIG = WEB_APP / "public" / "playground" / "config.js"


def test_static_files_exist():
    assert CONFIG.is_file()
    assert not (CONFIG.parent / "index.html").exists()
    assert (WEB_APP / "dashboard" / "features" / "tools.css").is_file()


@pytest.mark.parametrize("name", [PAGE / "page.tsx", FEATURE / "playground.tsx", FEATURE / "api.ts", CONFIG])
def test_no_html_injection_or_eval(name):
    src = name.read_text(encoding="utf-8")
    for pattern in (r"innerHTML", r"outerHTML", r"insertAdjacentHTML", r"document\.write",
                    r"\beval\s*\(", r"new\s+Function\s*\(", r"setTimeout\(\s*['\"]"):
        assert not re.search(pattern, src), f"{name} uses {pattern}"


def test_no_external_assets():
    html = (PAGE / "page.tsx").read_text(encoding="utf-8")
    assert not re.search(r"(src|href)=\"(https?:)?//", html), "the page must not load CDNs or web fonts"
    assert "simulated traffic" in html


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _get(url: str) -> tuple[int, bytes, str]:
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, r.read(), r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers.get("Content-Type", "")


@pytest.fixture(scope="module")
def dev_server():
    port = _free_port()
    env = {**os.environ, "KASAUTI_PLAYGROUND_SECRET": "test-secret-0123456789abcdef"}
    env.pop("KASAUTI_PLAYGROUND_DISABLED", None)
    proc = subprocess.Popen([sys.executable, "-m", "kasauti.playground.dev", "--port", str(port)], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                if proc.poll() is not None:
                    pytest.fail("dev server exited early")
                time.sleep(0.1)
        yield base
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_dev_server_serves_page_and_presets(dev_server):
    if (WEB_APP / "out" / "index.html").exists():
        for path in ("/playground/index.html", "/playground/"):
            status, body, ctype = _get(dev_server + path)
            assert status == 200 and ctype.startswith("text/html") and b"Configuration replay playground" in body
    status, body, _ = _get(dev_server + "/playground/config.js")
    assert status == 200 and b"KASAUTI_API" in body
    status, body, ctype = _get(dev_server + "/api/playground/presets")
    assert status == 200 and ctype.startswith("application/json")
    data = json.loads(body)
    assert [p["id"] for p in data["presets"]] == ["N1", "N2", "S6", "TAMPER", "ALLATONCE"]
    assert data["baselines"]["risk-features"]["version"] == 42      # the page diffs against this
    status, _, _ = _get(dev_server + "/playground/../../pyproject.toml")
    assert status == 404
