"""How services read their AppConfig configuration.

In production a service calls ``get_config(profile)``, which reads the
AppConfig agent on localhost. During replay Kasauti installs a snapshot with
``config_override`` so the same code reads the baseline or candidate version
instead. Every read is recorded, so a behaviour record knows which profile
versions were actually served (§7.1).
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import os
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

_override: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "kasauti_config_override", default=None
)
_reads: contextvars.ContextVar[list[dict[str, Any]] | None] = contextvars.ContextVar(
    "kasauti_config_reads", default=None
)

AGENT_URL = os.environ.get("KASAUTI_APPCONFIG_AGENT", "http://localhost:2772")
APP = os.environ.get("KASAUTI_APP", "chillar-pay")
ENV = os.environ.get("KASAUTI_ENV", "prod")


def content_digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


@contextmanager
def config_override(snapshot: dict[str, Any]) -> Iterator[list[dict[str, Any]]]:
    """Serve ``snapshot`` ({profile: {"version": n, "data": {...}}}) to get_config."""
    reads: list[dict[str, Any]] = []
    t1 = _override.set(snapshot)
    t2 = _reads.set(reads)
    try:
        yield reads
    finally:
        _override.reset(t1)
        _reads.reset(t2)


def _record(profile: str, version: Any, digest: str | None) -> None:
    reads = _reads.get()
    if reads is not None and not any(r["profile"] == profile for r in reads):
        reads.append({"profile": profile, "version": version, "digest": digest})


def get_config(profile: str) -> dict[str, Any]:
    snap = _override.get()
    if snap is not None:
        entry = snap[profile]
        _record(profile, entry.get("version"), entry.get("digest"))
        return entry["data"]
    url = f"{AGENT_URL}/applications/{APP}/environments/{ENV}/configurations/{profile}"
    with urllib.request.urlopen(url, timeout=2) as resp:  # noqa: S310 (localhost agent)
        body = resp.read()
        version = resp.headers.get("Configuration-Version")
    # Fallback when the agent exposes no version header: the digest of the content
    # served is looked up against the version index (§7.1, v0.4.1).
    _record(profile, version, content_digest(body))
    return json.loads(body)
