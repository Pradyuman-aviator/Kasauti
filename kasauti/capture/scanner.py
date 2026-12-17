"""Write-time privacy & secret scanner (§7.3, #33).

Scans serialized capsules, logs, and outputs using regexes and Shannon entropy
for planted canary markers, credentials/secrets (AKIA AWS keys, JWTs,
high-entropy tokens), and un-pseudonymized PII (Aadhaar, PAN, +91 mobile, UPI
handles, and email addresses).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

_CANARY_MARKER_RE = re.compile(r"\b(?:kasauti_canary|canary)[_-][A-Za-z0-9_-]+\b", re.IGNORECASE)
_AWS_KEY_RE = re.compile(r"(?<![A-Z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}(?![A-Z0-9])")
_JWT_RE = re.compile(
    r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}(?![A-Za-z0-9_-])"
)
_EMAIL_RE = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![A-Za-z0-9.-])"
)
_UPI_RE = re.compile(
    r"(?<![A-Za-z0-9._-])[A-Za-z0-9._-]{2,}@[A-Za-z][A-Za-z0-9]{1,}(?![A-Za-z0-9]|\.[A-Za-z])"
)
_MOBILE_RE = re.compile(r"(?<!\d)\+91[-\s]?[6-9]\d{9}(?!\d)")
_PAN_RE = re.compile(r"(?<![A-Za-z0-9])[A-Z]{5}[0-9]{4}[A-Z](?![A-Za-z0-9])")
_AADHAAR_RE = re.compile(
    r"(?<![0-9A-Za-z_+-])[2-9]\d{3}(?:([ -])\d{4}\1\d{4}|\d{8})(?![0-9A-Za-z_-])"
)
_CONTEXT_AADHAAR_RE = re.compile(
    r"""(?i)\baadhaar?\b["']?\s*[:=]\s*["']?(\d{4}(?:([ -])\d{4}\2\d{4}|\d{8}))(?![0-9A-Za-z_-])"""
)

_TOKEN_RE = re.compile(r"[A-Za-z0-9+/!$%^&*~_-]{20,}={0,2}")
_AWS_ARN_ACCT_RE = re.compile(r"\barn:aws:[a-z0-9-]+:[a-z0-9-]*:(\d{12}):")
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
_CAPSULE_ID_RE = re.compile(r"^cap_[0-9A-Za-z]{16,32}$")
_SECRET_PREFIXES = (
    "sk_live_", "sk_test_", "rk_live_", "rk_test_", "pk_live_", "whsec_",
    "ghp_", "gho_", "ghu_", "ghs_", "glpat-", "xoxb-", "xoxp-", "xoxa-", "AIza",
)


@dataclass(frozen=True)
class Finding:
    """Single detection reported by the write-time privacy scanner."""

    kind: str
    match: str
    start: int
    end: int
    detail: str = ""


def shannon_entropy(text: str) -> float:
    """Return Shannon entropy in bits per character for ``text``."""
    if not text:
        return 0.0
    n = len(text)
    counts = Counter(text)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def _char_classes(token: str) -> int:
    has_lower = any("a" <= ch <= "z" for ch in token)
    has_upper = any("A" <= ch <= "Z" for ch in token)
    has_digit = any("0" <= ch <= "9" for ch in token)
    has_sym = any(ch in "+/=!$%^&*~-" for ch in token)
    return int(has_lower) + int(has_upper) + int(has_digit) + int(has_sym)


def _overlaps(spans: list[tuple[int, int]], start: int, end: int) -> bool:
    return any(not (end <= s or start >= e) for s, e in spans)


def _add_regex_findings(
    blob: str,
    pattern: re.Pattern[str],
    kind: str,
    findings: list[Finding],
    spans: list[tuple[int, int]],
    *,
    group: int = 0,
    dedupe: bool = True,
) -> None:
    for m in pattern.finditer(blob):
        start, end = m.span(group)
        if dedupe and _overlaps(spans, start, end):
            continue
        findings.append(Finding(kind=kind, match=m.group(group), start=start, end=end))
        spans.append((start, end))


def scan(
    blob: str,
    markers: Iterable[str] = (),
    *,
    include_pii: bool = True,
    entropy_threshold: float = 4.15,
) -> list[Finding]:
    """Scan ``blob`` for canary markers, secrets, high-entropy tokens, and PII.

    Set ``include_pii=False`` (or call :func:`scan_canaries`) to scan only for
    planted canary markers and secrets without flagging shape-preserving PII
    patterns.
    """
    if not blob:
        return []

    findings: list[Finding] = []
    marker_spans: list[tuple[int, int]] = []
    structured_spans: list[tuple[int, int]] = []

    for marker in markers:
        if not marker:
            continue
        start = 0
        while (idx := blob.find(marker, start)) != -1:
            end = idx + len(marker)
            findings.append(Finding(kind="canary_marker", match=marker, start=idx, end=end))
            marker_spans.append((idx, end))
            start = end

    _add_regex_findings(blob, _CANARY_MARKER_RE, "canary_marker", findings, marker_spans)
    _add_regex_findings(blob, _AWS_KEY_RE, "aws_access_key", findings, structured_spans)
    _add_regex_findings(blob, _JWT_RE, "jwt", findings, structured_spans)

    arn_acct_spans = [m.span(1) for m in _AWS_ARN_ACCT_RE.finditer(blob)]

    if include_pii:
        _add_regex_findings(blob, _EMAIL_RE, "email", findings, structured_spans)
        _add_regex_findings(blob, _UPI_RE, "upi", findings, structured_spans)
        _add_regex_findings(blob, _MOBILE_RE, "mobile", findings, structured_spans)
        _add_regex_findings(blob, _PAN_RE, "pan", findings, structured_spans)
        aadhaar_excl = structured_spans + arn_acct_spans
        for m in _AADHAAR_RE.finditer(blob):
            start, end = m.span()
            if not _overlaps(aadhaar_excl, start, end):
                findings.append(Finding(kind="aadhaar", match=m.group(0), start=start, end=end))
                structured_spans.append((start, end))
        _add_regex_findings(blob, _CONTEXT_AADHAAR_RE, "aadhaar", findings, structured_spans, group=1)

    excluded_spans = marker_spans + structured_spans
    for m in _TOKEN_RE.finditer(blob):
        start, end = m.span()
        if _overlaps(excluded_spans, start, end):
            continue
        tok = m.group(0)
        if _UUID_RE.fullmatch(tok) or _CAPSULE_ID_RE.fullmatch(tok):
            continue
        ent = shannon_entropy(tok)
        has_prefix = tok.startswith(_SECRET_PREFIXES)
        if (has_prefix and ent >= 3.5) or (ent >= entropy_threshold and _char_classes(tok) >= 2):
            findings.append(
                Finding(
                    kind="high_entropy_token",
                    match=tok,
                    start=start,
                    end=end,
                    detail=f"entropy={ent:.2f}",
                )
            )
            excluded_spans.append((start, end))

    findings.sort(key=lambda f: (f.start, f.end))
    return findings


def scan_canaries(blob: str, markers: Iterable[str] = ()) -> list[Finding]:
    """Scan ``blob`` for planted canary markers and unredacted secrets."""
    return scan(blob, markers=markers, include_pii=False)


def should_drop(
    capsule_json: str,
    markers: Iterable[str] = (),
    *,
    include_pii: bool = True,
) -> bool:
    """Return True if the write-time scanner flags ``capsule_json``."""
    return bool(scan(capsule_json, markers=markers, include_pii=include_pii))
