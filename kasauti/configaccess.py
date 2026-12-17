"""How services read their AppConfig configuration.

In production a service calls ``get_config(profile)``, which reads the
AppConfig agent on localhost. During replay Kasauti installs a snapshot with
``config_override`` so the same code reads the baseline or candidate version
instead. Capture and replay record the first read for each profile so a
behaviour record can report which versions were served (§7.1).
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import os
import urllib.request
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

_override: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "kasauti_config_override", default=None
)
_reads: contextvars.ContextVar[list[dict[str, Any]] | None] = contextvars.ContextVar(
    "kasauti_config_reads", default=None
)
_versions: contextvars.ContextVar[Mapping[str, Mapping[str, str | int]] | None] = contextvars.ContextVar(
    "kasauti_config_versions", default=None
)

AGENT_URL = os.environ.get("KASAUTI_APPCONFIG_AGENT", "http://localhost:2772")
APP = os.environ.get("KASAUTI_APP", "chillar-pay")
ENV = os.environ.get("KASAUTI_ENV", "prod")


def content_digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


@contextmanager
def capture_config_reads(
    version_index: Mapping[str, Mapping[str, str | int]] | None = None,
) -> Iterator[list[dict[str, Any]]]:
    """Collect config reads using an optional profile-to-digest-to-version index."""
    reads: list[dict[str, Any]] = []
    reads_token = _reads.set(reads)
    versions_token = _versions.set(version_index)
    try:
        yield reads
    finally:
        _versions.reset(versions_token)
        _reads.reset(reads_token)


@contextmanager
def config_override(snapshot: dict[str, Any]) -> Iterator[list[dict[str, Any]]]:
    """Serve ``snapshot`` ({profile: {"version": n, "data": {...}}}) to get_config."""
    token = _override.set(snapshot)
    try:
        with capture_config_reads() as reads:
            yield reads
    finally:
        _override.reset(token)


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
        version = resp.headers.get("Configuration-Version") or None
    digest = content_digest(body)
    version_index = _versions.get()
    if version is None and version_index is not None:
        version = version_index.get(profile, {}).get(digest)
    _record(profile, version, digest)
    return json.loads(body)
