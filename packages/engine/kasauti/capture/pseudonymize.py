"""In-process shape-preserving pseudonymizer (§7.3, §10.3, #33).

Replaces personal data consistently within a capsule using HMAC-SHA256 with a
random per-capsule key that is discarded when ``pseudonymize`` returns.
Preserves lengths, character classes, Unicode scripts, and valid checksums
(Verhoeff for Aadhaar, Luhn for payment cards) while keeping amounts, merchant
categories, and other business numbers untouched.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import string
import unicodedata
from dataclasses import dataclass, field
from typing import Any

PII_TYPES: tuple[str, ...] = ("mobile", "aadhaar", "pan", "upi", "email", "card", "name")

_VERHOEFF_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_VERHOEFF_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)
_VERHOEFF_INV = (0, 4, 3, 2, 1, 5, 6, 7, 8, 9)

_UNICODE_LETTER_RANGES: tuple[tuple[int, int], ...] = (
    (0x00C0, 0x00D6),  # Latin-1 uppercase
    (0x00D8, 0x00DE),
    (0x00E0, 0x00F6),  # Latin-1 lowercase
    (0x00F8, 0x00FE),
    (0x0915, 0x0939),  # Devanagari consonants
    (0x0995, 0x09B9),  # Bengali consonants
    (0x0A15, 0x0A39),  # Gurmukhi consonants
    (0x0A95, 0x0AB9),  # Gujarati consonants
    (0x0B15, 0x0B39),  # Oriya consonants
    (0x0B95, 0x0BB9),  # Tamil consonants
    (0x0C15, 0x0C39),  # Telugu consonants
    (0x0C95, 0x0CB9),  # Kannada consonants
    (0x0D15, 0x0D39),  # Malayalam consonants
)

_PROTECTED_FIELDS = frozenset({
    "amount", "total", "subtotal", "fee", "tax", "price", "cost", "discount",
    "balance", "currency", "rate", "mdr_rate", "risk_score", "score",
    "merchant_category", "mcc", "category", "category_code", "status",
    "status_code", "http_status", "version", "ttl", "timestamp", "ts",
    "created_at", "updated_at", "recorded_at", "duration", "latency",
    "cpu_ms", "wall_ms", "mem_mb", "gap_ms", "step", "count", "txn_count",
    "velocity", "velocity_1h", "limit", "threshold", "quantity", "qty", "port",
    "code_sha256", "body_sha256", "sha256", "digest", "signature", "capsule_id",
    "payment_id", "request_id", "trace_id", "order_id", "transaction_id",
    "txn_id", "merchant_id", "invoice_id", "invoice_no", "invoice_number",
    "order_no", "order_number", "reference_id", "reference_no",
    "reference_number", "receipt_no", "receipt_number", "tracking_id",
    "batch_id", "run_id", "deployment_id", "deployment_number",
    "attestation_id", "capture_prob", "request_class", "channel", "kyc_status",
    "decision", "fallback", "profile", "app", "env", "environment", "checksum",
    "hash",
})

_EXACT_FIELD_HINTS: dict[str, str] = {
    "mobile": "mobile", "mobiles": "mobile", "mobile_no": "mobile",
    "mobile_number": "mobile", "mobile_numbers": "mobile", "phone": "mobile",
    "phones": "mobile", "phone_no": "mobile", "phone_number": "mobile",
    "phone_numbers": "mobile", "contact_number": "mobile", "msisdn": "mobile",
    "tel": "mobile", "telephone": "mobile", "whatsapp": "mobile",
    "aadhaar": "aadhaar", "aadhaars": "aadhaar", "aadhar": "aadhaar",
    "aadhaar_no": "aadhaar", "aadhaar_number": "aadhaar",
    "aadhar_no": "aadhaar", "aadhar_number": "aadhaar", "uidai": "aadhaar",
    "pan": "pan", "pans": "pan", "pan_no": "pan", "pan_number": "pan", "pan_id": "pan",
    "upi": "upi", "upis": "upi", "upi_id": "upi", "upi_handle": "upi",
    "upi_handles": "upi", "vpa": "upi", "payer_vpa": "upi", "payee_vpa": "upi",
    "email": "email", "emails": "email", "email_id": "email",
    "email_address": "email", "e_mail": "email", "mail": "email",
    "user_email": "email", "customer_email": "email",
    "card": "card", "cards": "card", "card_no": "card", "card_number": "card",
    "card_numbers": "card", "cc": "card", "cc_no": "card", "cc_number": "card",
    "debit_card": "card", "credit_card": "card",
    "name": "name", "names": "name", "first_name": "name", "last_name": "name",
    "middle_name": "name", "full_name": "name", "given_name": "name",
    "family_name": "name", "surname": "name", "customer_name": "name",
    "customer_names": "name", "user_name": "name", "holder_name": "name",
    "cardholder_name": "name", "beneficiary_name": "name",
    "recipient_name": "name", "payer_name": "name", "payee_name": "name",
    "contact_name": "name", "person_name": "name", "sender_name": "name",
    "receiver_name": "name", "owner_name": "name", "account_holder": "name",
    "account_holder_name": "name", "fname": "name", "lname": "name", "cname": "name",
}

_NAME_SUFFIX_RE = re.compile(
    r"(?:^|_)(?:first|last|middle|full|given|family|customer|user|holder|"
    r"cardholder|beneficiary|recipient|payer|payee|contact|person|sender|"
    r"receiver|owner|account_holder)_names?$"
)

_FULL_MOBILE_RE = re.compile(r"^(?P<prefix>\+91[-\s]?)(?P<body>[6-9]\d{9})$")
_BARE_MOBILE_RE = re.compile(r"^(?P<body>[6-9]\d{9})$")
_FIELD_MOBILE_RE = re.compile(
    r"^(?:(?P<prefix>(?:\+91|91|0)[-\s]?)(?=[6-9]\d{9}))?(?P<body>\d{10})$"
)
_FULL_AADHAAR_RE = re.compile(r"^(?P<d1>[2-9]\d{3})(?P<sep>[ -]?)(?P<d2>\d{4})(?P=sep)(?P<d3>\d{4})$")
_FIELD_AADHAAR_RE = re.compile(r"^(?P<d1>\d{4})(?P<sep>[ -]?)(?P<d2>\d{4})(?P=sep)(?P<d3>\d{4})$")
_FULL_PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
_FIELD_PAN_RE = re.compile(r"^[A-Za-z]{5}[0-9]{4}[A-Za-z]$")
_FULL_EMAIL_RE = re.compile(r"^(?P<local>[A-Za-z0-9._%+-]+)@(?P<domain>[A-Za-z0-9.-]+\.[A-Za-z]{2,})$")
_FULL_UPI_RE = re.compile(r"^(?P<local>[A-Za-z0-9._-]{2,})@(?P<bank>[A-Za-z][A-Za-z0-9]{1,})$")
_FULL_CARD_RE = re.compile(r"^(?:\d[ -]?){12,18}\d$")

_INLINE_EMAIL_RE = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![A-Za-z0-9.-])"
)
_INLINE_UPI_RE = re.compile(
    r"(?<![A-Za-z0-9._-])[A-Za-z0-9._-]{2,}@[A-Za-z][A-Za-z0-9]{1,}(?![A-Za-z0-9]|\.[A-Za-z])"
)
_INLINE_MOBILE_RE = re.compile(
    r"(?<![0-9A-Za-z_])(?:\+91[-\s]?[6-9]\d{9}|(?<![.-])[6-9]\d{9}(?![.-]))(?![0-9A-Za-z_])"
)
_INLINE_AADHAAR_RE = re.compile(
    r"(?<![0-9A-Za-z_+-])[2-9]\d{3}(?:([ -])\d{4}\1\d{4}|\d{8})(?![0-9A-Za-z_-])"
)
_INLINE_PAN_RE = re.compile(r"(?<![A-Za-z0-9])[A-Z]{5}[0-9]{4}[A-Z](?![A-Za-z0-9])")
_INLINE_CARD_RE = re.compile(r"(?<![0-9A-Za-z_-])[2-6](?:[ -]?\d){12,18}(?![0-9A-Za-z_-])")
_AWS_ARN_ACCT_RE = re.compile(r"\barn:aws:[a-z0-9-]+:[a-z0-9-]*:(\d{12}):")


@dataclass
class PseudonymizeReport:
    """Summary counts for a single capsule pseudonymization pass."""

    counts: dict[str, int] = field(default_factory=lambda: {k: 0 for k in PII_TYPES})
    collisions: int = 0
    scheme: str = "hmac-shape-v1"

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    def to_json(self) -> dict[str, Any]:
        return {
            "scheme": self.scheme,
            "counts": dict(self.counts),
            "collisions": self.collisions,
            "total": self.total,
        }


def verhoeff_check_digit(payload: str) -> str:
    """Compute the Verhoeff check digit for a numeric prefix."""
    c = 0
    for i, ch in enumerate(reversed(payload), start=1):
        c = _VERHOEFF_D[c][_VERHOEFF_P[i % 8][int(ch)]]
    return str(_VERHOEFF_INV[c])


def verhoeff_valid(number: str) -> bool:
    """Return True if ``number`` consists of digits and passes the Verhoeff check."""
    if not number or not number.isdigit():
        return False
    c = 0
    for i, ch in enumerate(reversed(number)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[i % 8][int(ch)]]
    return c == 0


def luhn_check_digit(payload: str) -> str:
    """Compute the Luhn check digit for a numeric card prefix."""
    total = 0
    for i, ch in enumerate(reversed(payload)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return str((10 - (total % 10)) % 10)


def luhn_valid(number: str) -> bool:
    """Return True if ``number`` consists of digits and passes the Luhn check."""
    if not number or not number.isdigit():
        return False
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _normalize_key(name: str) -> str:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    return re.sub(r"[-\s]+", "_", s).lower().strip("_")


def _field_hint(name: str | None) -> str | None:
    if not name:
        return None
    norm = _normalize_key(name)
    if norm in _PROTECTED_FIELDS:
        return "protected"
    if norm in _EXACT_FIELD_HINTS:
        return _EXACT_FIELD_HINTS[norm]
    if _NAME_SUFFIX_RE.search(norm):
        return "name"
    for suffix, ptype in (
        ("_mobile", "mobile"), ("_mobile_no", "mobile"), ("_mobile_number", "mobile"),
        ("_phone", "mobile"), ("_phone_no", "mobile"), ("_phone_number", "mobile"),
        ("_email", "email"), ("_email_address", "email"),
        ("_card_number", "card"), ("_card_no", "card"),
        ("_aadhaar", "aadhaar"), ("_aadhar", "aadhaar"),
        ("_upi", "upi"), ("_vpa", "upi"),
    ):
        if norm.endswith(suffix):
            return ptype
    return None


def _prf_ints(key: bytes, label: str, value: str, count: int, attempt: int = 0) -> list[int]:
    msg = f"{label}:{attempt}:{value}".encode()
    buf = bytearray()
    counter = 0
    needed = count * 4
    while len(buf) < needed:
        buf.extend(hmac.new(key, msg + b":" + counter.to_bytes(4, "big"), hashlib.sha256).digest())
        counter += 1
    return [int.from_bytes(buf[i * 4 : (i + 1) * 4], "big") for i in range(count)]


def _map_char(ch: str, r: int) -> str:
    if "a" <= ch <= "z":
        return string.ascii_lowercase[r % 26]
    if "A" <= ch <= "Z":
        return string.ascii_uppercase[r % 26]
    if "0" <= ch <= "9":
        return string.digits[r % 10]
    code = ord(ch)
    for lo, hi in _UNICODE_LETTER_RANGES:
        if lo <= code <= hi:
            return chr(lo + (r % (hi - lo + 1)))
    if unicodedata.category(ch).startswith("L"):
        return (string.ascii_uppercase if ch.isupper() else string.ascii_lowercase)[r % 26]
    return ch


def _shape_preserve(text: str, key: bytes, label: str, seed_val: str, attempt: int = 0) -> str:
    ints = _prf_ints(key, label, seed_val, len(text), attempt)
    return "".join(_map_char(ch, r) for ch, r in zip(text, ints, strict=True))


def _reformat_digits(template: str, digits: str) -> str:
    it = iter(digits)
    return "".join(next(it) if ch.isdigit() else ch for ch in template)


class _CapsuleSession:
    def __init__(self, key: bytes) -> None:
        self.key = key
        self.report = PseudonymizeReport()
        self._forward: dict[tuple[str, str], str] = {}
        self._reverse: dict[tuple[str, str], str] = {}

    def _resolve(self, kind: str, canonical: str, builder: Any) -> str:
        fk = (kind, canonical)
        if fk in self._forward:
            self.report.counts[kind] += 1
            return self._forward[fk]

        chosen: str | None = None
        for attempt in range(64):
            cand = builder(attempt)
            rk = (kind, cand)
            owner = self._reverse.get(rk)
            if owner is None or owner == canonical:
                chosen = cand
                break
            if attempt == 0:
                self.report.collisions += 1

        if chosen is None:
            chosen = builder(0)
        self._forward[fk] = chosen
        self._reverse[(kind, chosen)] = canonical
        self.report.counts[kind] += 1
        return chosen

    def _pseudo_mobile(self, raw: str, prefix: str, body: str) -> str:
        def build(attempt: int) -> str:
            ints = _prf_ints(self.key, "mobile", body, 10, attempt)
            first = "6789"[ints[0] % 4]
            rest = "".join(string.digits[r % 10] for r in ints[1:])
            return first + rest

        pseudo_body = self._resolve("mobile", body, build)
        return f"{prefix}{pseudo_body}"

    def _pseudo_aadhaar(self, raw: str) -> str:
        digits = "".join(ch for ch in raw if ch.isdigit())

        def build(attempt: int) -> str:
            ints = _prf_ints(self.key, "aadhaar", digits, 11, attempt)
            first = "23456789"[ints[0] % 8]
            body = first + "".join(string.digits[r % 10] for r in ints[1:])
            return body + verhoeff_check_digit(body)

        pseudo_digits = self._resolve("aadhaar", digits, build)
        return _reformat_digits(raw, pseudo_digits)

    def _pseudo_pan(self, raw: str) -> str:
        canonical = raw.upper()

        def build(attempt: int) -> str:
            ints = _prf_ints(self.key, "pan", canonical, 10, attempt)
            out = []
            for i, (orig_ch, r) in enumerate(zip(raw, ints, strict=True)):
                if 5 <= i <= 8:
                    out.append(string.digits[r % 10])
                else:
                    alpha = string.ascii_lowercase if orig_ch.islower() else string.ascii_uppercase
                    out.append(alpha[r % 26])
            return "".join(out)

        return self._resolve("pan", canonical, build)

    def _pseudo_upi(self, local: str, bank: str) -> str:
        canonical = f"{local}@{bank}"

        def build(attempt: int) -> str:
            pseudo_local = _shape_preserve(local, self.key, "upi", canonical, attempt)
            return f"{pseudo_local}@{bank}"

        return self._resolve("upi", canonical, build)

    def _pseudo_email(self, local: str, domain: str) -> str:
        canonical = f"{local}@{domain}"

        def build(attempt: int) -> str:
            pseudo_local = _shape_preserve(local, self.key, "email_local", canonical, attempt)
            pseudo_domain = _shape_preserve(domain, self.key, "email_domain", domain, attempt)
            return f"{pseudo_local}@{pseudo_domain}"

        return self._resolve("email", canonical, build)

    def _pseudo_card(self, raw: str) -> str:
        digits = "".join(ch for ch in raw if ch.isdigit())
        n = len(digits)

        def build(attempt: int) -> str:
            ints = _prf_ints(self.key, "card", digits, n - 1, attempt)
            first = "23456"[ints[0] % 5]
            payload = first + "".join(string.digits[r % 10] for r in ints[1:])
            return payload + luhn_check_digit(payload)

        pseudo_digits = self._resolve("card", digits, build)
        return _reformat_digits(raw, pseudo_digits)

    def _pseudo_name(self, raw: str) -> str:
        def build(attempt: int) -> str:
            return _shape_preserve(raw, self.key, "name", raw, attempt)

        return self._resolve("name", raw, build)

    def _walk_string_by_hint(self, val: str, hint: str | None) -> str | None:
        if not val.strip():
            return val
        if hint == "name":
            return self._pseudo_name(val)
        if hint == "mobile":
            m = _FIELD_MOBILE_RE.fullmatch(val)
            if m:
                return self._pseudo_mobile(val, m.group("prefix") or "", m.group("body"))
        if hint == "aadhaar" and _FIELD_AADHAAR_RE.fullmatch(val):
            return self._pseudo_aadhaar(val)
        if hint == "pan" and _FIELD_PAN_RE.fullmatch(val):
            return self._pseudo_pan(val)
        if hint == "upi":
            m = _FULL_UPI_RE.fullmatch(val)
            if m:
                return self._pseudo_upi(m.group("local"), m.group("bank"))
            if "@" in val:
                local, _, bank = val.partition("@")
                if local and bank:
                    return self._pseudo_upi(local, bank)
        if hint == "email":
            m = _FULL_EMAIL_RE.fullmatch(val)
            if m:
                return self._pseudo_email(m.group("local"), m.group("domain"))
            if "@" in val:
                local, _, domain = val.partition("@")
                if local and domain:
                    return self._pseudo_email(local, domain)
        if hint == "card" and _FULL_CARD_RE.fullmatch(val):
            digits = "".join(ch for ch in val if ch.isdigit())
            if 13 <= len(digits) <= 19:
                return self._pseudo_card(val)
        return None

    def _walk_string_by_pattern(self, val: str) -> str:
        if not val:
            return val
        if m := _FULL_EMAIL_RE.fullmatch(val):
            return self._pseudo_email(m.group("local"), m.group("domain"))
        if m := _FULL_UPI_RE.fullmatch(val):
            return self._pseudo_upi(m.group("local"), m.group("bank"))
        if m := _FULL_MOBILE_RE.fullmatch(val):
            return self._pseudo_mobile(val, m.group("prefix"), m.group("body"))
        if m := _BARE_MOBILE_RE.fullmatch(val):
            return self._pseudo_mobile(val, "", m.group("body"))
        if _FULL_AADHAAR_RE.fullmatch(val):
            return self._pseudo_aadhaar(val)
        if _FULL_PAN_RE.fullmatch(val):
            return self._pseudo_pan(val)
        if _FULL_CARD_RE.fullmatch(val):
            digits = "".join(ch for ch in val if ch.isdigit())
            if 13 <= len(digits) <= 19 and digits[0] in "23456" and luhn_valid(digits):
                return self._pseudo_card(val)
        return self._replace_inline(val)

    def _replace_inline(self, text: str) -> str:
        if not any(ch in text for ch in ("@", "+")) and not any(ch.isdigit() for ch in text):
            return text

        edits: list[tuple[int, int, str]] = []

        def overlaps(start: int, end: int) -> bool:
            return any(not (end <= s or start >= e) for s, e, _ in edits)

        for m in _INLINE_EMAIL_RE.finditer(text):
            if not overlaps(m.start(), m.end()):
                local, domain = m.group(0).split("@", 1)
                edits.append((m.start(), m.end(), self._pseudo_email(local, domain)))

        for m in _INLINE_UPI_RE.finditer(text):
            if not overlaps(m.start(), m.end()):
                local, bank = m.group(0).split("@", 1)
                edits.append((m.start(), m.end(), self._pseudo_upi(local, bank)))

        for m in _INLINE_PAN_RE.finditer(text):
            if not overlaps(m.start(), m.end()):
                edits.append((m.start(), m.end(), self._pseudo_pan(m.group(0))))

        for m in _INLINE_MOBILE_RE.finditer(text):
            if not overlaps(m.start(), m.end()) and m.group(0).startswith("+91"):
                raw = m.group(0)
                fm = _FULL_MOBILE_RE.fullmatch(raw)
                if fm:
                    edits.append((m.start(), m.end(), self._pseudo_mobile(raw, fm.group("prefix"), fm.group("body"))))

        for m in _INLINE_CARD_RE.finditer(text):
            if not overlaps(m.start(), m.end()):
                raw = m.group(0)
                digits = "".join(ch for ch in raw if ch.isdigit())
                if 13 <= len(digits) <= 19 and luhn_valid(digits):
                    edits.append((m.start(), m.end(), self._pseudo_card(raw)))

        arn_acct_spans = [m.span(1) for m in _AWS_ARN_ACCT_RE.finditer(text)]

        def aadhaar_overlaps(start: int, end: int) -> bool:
            return overlaps(start, end) or any(not (end <= s or start >= e) for s, e in arn_acct_spans)

        for m in _INLINE_AADHAAR_RE.finditer(text):
            if not aadhaar_overlaps(m.start(), m.end()):
                edits.append((m.start(), m.end(), self._pseudo_aadhaar(m.group(0))))

        for m in _INLINE_MOBILE_RE.finditer(text):
            if not overlaps(m.start(), m.end()):
                raw = m.group(0)
                if fm := _FULL_MOBILE_RE.fullmatch(raw):
                    rep = self._pseudo_mobile(raw, fm.group("prefix"), fm.group("body"))
                else:
                    rep = self._pseudo_mobile(raw, "", raw)
                edits.append((m.start(), m.end(), rep))

        if not edits:
            return text

        edits.sort(key=lambda item: item[0])
        parts: list[str] = []
        cursor = 0
        for start, end, rep in edits:
            parts.append(text[cursor:start])
            parts.append(rep)
            cursor = end
        parts.append(text[cursor:])
        return "".join(parts)

    def walk(self, obj: Any, field_name: str | None = None) -> Any:
        if isinstance(obj, dict):
            return {k: self.walk(v, str(k)) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.walk(item, field_name) for item in obj]
        if isinstance(obj, tuple):
            return tuple(self.walk(item, field_name) for item in obj)
        if isinstance(obj, bool) or obj is None or isinstance(obj, float):
            return obj

        hint = _field_hint(field_name)
        if hint == "protected":
            return obj

        if isinstance(obj, int):
            s = str(obj)
            if hint == "aadhaar" and len(s) == 12:
                return int(self._pseudo_aadhaar(s))
            if hint == "mobile" and len(s) == 10 and s[0] in "6789":
                return int(self._pseudo_mobile(s, "", s))
            if hint == "card" and 13 <= len(s) <= 19:
                return int(self._pseudo_card(s))
            return obj

        if isinstance(obj, str):
            if hint is not None:
                res = self._walk_string_by_hint(obj, hint)
                if res is not None:
                    return res
            return self._walk_string_by_pattern(obj)

        return obj


class Pseudonymizer:
    """Shape-preserving HMAC-SHA256 pseudonymizer for Kasauti capsules."""

    def __init__(self, key: bytes | None = None) -> None:
        self._key = bytes(key) if key is not None else None

    def pseudonymize(self, obj: Any) -> tuple[Any, PseudonymizeReport]:
        """Walk ``obj`` recursively and replace PII using a per-capsule key."""
        capsule_key = self._key if self._key is not None else os.urandom(32)
        session = _CapsuleSession(capsule_key)
        try:
            new_obj = session.walk(obj)
            return new_obj, session.report
        finally:
            del capsule_key
