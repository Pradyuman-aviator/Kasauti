import copy
import json
import re

from demo.chillar_pay import data as chillar_data
from kasauti.capture.pseudonymize import (
    Pseudonymizer,
    luhn_valid,
    verhoeff_valid,
)
from kasauti.capture.scanner import (
    scan,
    scan_canaries,
    shannon_entropy,
    should_drop,
)


def _sample_capsule() -> dict:
    return {
        "capsule_id": "cap_01JFX9K2M4N6P8Q0R2S4T6V8",
        "request_class": "score_payment:upi_collect",
        "recorded_at": "2026-12-17T10:31:07Z",
        "event": {
            "payment_id": "p_42_00001",
            "amount": 499.0,
            "fee": 8.98,
            "merchant_category": "5411",
            "velocity_1h": 3,
            "device": {"is_new": False, "txn_count": 18},
            "customer": {
                "customer_name": "Priya Nair",
                "first_name": "Priya",
                "mobile": "+919876543210",
                "alt_phone": "9876543210",
                "aadhaar": "234567890126",
                "pan": "ABCDE1234F",
                "upi": "priya.nair@okicici",
                "email": "priya.nair@example.com",
                "card_number": "4111-1111-1111-1111",
            },
            "contacts": [
                {"name": "Priya Nair", "email": "priya.nair@example.com"},
                {"upi_id": "priya.nair@okicici", "phone": "+919876543210"},
            ],
        },
        "behaviour": {
            "status": 200,
            "body": {
                "decision": "APPROVE",
                "risk_score": 0.14,
                "payer_vpa": "priya.nair@okicici",
            },
            "outcome": {"exception": None},
        },
        "logs": [
            "Checking PAN ABCDE1234F for +919876543210 via priya.nair@example.com",
        ],
    }


def test_verhoeff_and_luhn_validity_after_pseudonymization():
    raw = {
        "aadhaar_plain": "234567890126",
        "aadhaar_dashed": "2345-6789-0126",
        "aadhaar_spaced": "2345 6789 0126",
        "card_visa": "4111111111111111",
        "card_dashed": "4111-1111-1111-1111",
        "card_amex": "378282246310005",
    }
    pseudo, report = Pseudonymizer().pseudonymize(raw)

    for key in ("aadhaar_plain", "aadhaar_dashed", "aadhaar_spaced"):
        val = pseudo[key]
        assert len(val) == len(raw[key])
        assert val != raw[key]
        digits = "".join(ch for ch in val if ch.isdigit())
        assert len(digits) == 12
        assert digits[0] in "23456789"
        assert verhoeff_valid(digits)

    assert pseudo["aadhaar_dashed"][4] == "-" and pseudo["aadhaar_dashed"][9] == "-"
    assert pseudo["aadhaar_spaced"][4] == " " and pseudo["aadhaar_spaced"][9] == " "

    for key in ("card_visa", "card_dashed", "card_amex"):
        val = pseudo[key]
        assert len(val) == len(raw[key])
        assert val != raw[key]
        digits = "".join(ch for ch in val if ch.isdigit())
        assert luhn_valid(digits)

    assert pseudo["card_dashed"][4] == "-" and pseudo["card_dashed"][9] == "-"
    assert report.counts["aadhaar"] == 3
    assert report.counts["card"] == 3


def test_shape_preservation_for_all_pii_types():
    raw = {
        "mobile_plus": "+919876543210",
        "mobile_bare": "8765432109",
        "pan": "ABCDE1234F",
        "upi": "rahul.sharma@okicici",
        "email": "rahul.sharma@acme-pay.co.in",
        "name": "Priya Nair",
        "devanagari_name": "प्रिया",
    }
    # Force pattern detection on mobile/pan/upi/email by placing them in generic keys too
    generic = {
        "a": "+919876543210",
        "b": "8765432109",
        "c": "ABCDE1234F",
        "d": "rahul.sharma@okicici",
        "e": "rahul.sharma@acme-pay.co.in",
    }
    pseudo, report = Pseudonymizer(b"fixed-test-key").pseudonymize({"typed": raw, "generic": generic})

    p_typed = pseudo["typed"]
    p_gen = pseudo["generic"]

    assert re.fullmatch(r"\+91[6-9]\d{9}", p_typed["mobile_plus"])
    assert p_typed["mobile_plus"] == p_gen["a"]
    assert re.fullmatch(r"[6-9]\d{9}", p_typed["mobile_bare"])
    assert p_typed["mobile_bare"] == p_gen["b"]

    assert re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", p_typed["pan"])
    assert p_typed["pan"] == p_gen["c"]

    assert p_typed["upi"].endswith("@okicici")
    assert len(p_typed["upi"]) == len(raw["upi"])
    assert p_typed["upi"].split("@")[0][5] == "."
    assert p_typed["upi"] == p_gen["d"]

    local_p, dom_p = p_typed["email"].split("@")
    local_r, dom_r = raw["email"].split("@")
    assert len(local_p) == len(local_r)
    assert [len(x) for x in dom_p.split(".")] == [len(x) for x in dom_r.split(".")]
    assert dom_p != dom_r
    assert p_typed["email"] == p_gen["e"]

    assert len(p_typed["name"]) == len(raw["name"])
    assert p_typed["name"][0].isupper() and p_typed["name"][5] == " " and p_typed["name"][6].isupper()
    assert len(p_typed["devanagari_name"]) == len(raw["devanagari_name"])
    assert all("\u0900" <= ch <= "\u097f" for ch in p_typed["devanagari_name"])
    assert report.scheme == "hmac-shape-v1"


def test_consistency_within_capsule_and_difference_across_capsules():
    capsule = _sample_capsule()
    original = copy.deepcopy(capsule)

    p1 = Pseudonymizer()
    p2 = Pseudonymizer()
    out1, report1 = p1.pseudonymize(capsule)
    out2, _ = p2.pseudonymize(capsule)
    # Even reusing the same Pseudonymizer(key=None) instance makes a fresh per-capsule key
    out3, _ = p1.pseudonymize(capsule)

    # Original input is never mutated
    assert capsule == original

    # Consistent within one capsule
    ev1 = out1["event"]
    assert ev1["customer"]["customer_name"] == ev1["contacts"][0]["name"]
    assert ev1["customer"]["email"] == ev1["contacts"][0]["email"]
    assert ev1["customer"]["upi"] == ev1["contacts"][1]["upi_id"]
    assert ev1["customer"]["upi"] == out1["behaviour"]["body"]["payer_vpa"]
    assert ev1["customer"]["mobile"] == ev1["contacts"][1]["phone"]
    assert ev1["customer"]["mobile"] == "+91" + ev1["customer"]["alt_phone"]
    assert ev1["customer"]["pan"] in out1["logs"][0]
    assert ev1["customer"]["mobile"] in out1["logs"][0]
    assert ev1["customer"]["email"] in out1["logs"][0]

    # Different across capsules
    assert out1["event"]["customer"]["pan"] != out2["event"]["customer"]["pan"]
    assert out1["event"]["customer"]["email"] != out2["event"]["customer"]["email"]
    assert out1["event"]["customer"]["aadhaar"] != out2["event"]["customer"]["aadhaar"]
    assert out1["event"]["customer"]["mobile"] != out3["event"]["customer"]["mobile"]
    assert out1["event"]["customer"]["card_number"] != out3["event"]["customer"]["card_number"]

    assert report1.total >= 12
    assert report1.collisions == 0


def test_amounts_merchant_categories_and_business_numbers_unchanged():
    raw = {
        "amount": 499.0,
        "amount_int": 9876543210,
        "merchant_category": "5411",
        "mcc": "5411",
        "fee": 12.34,
        "risk_score": 0.91,
        "velocity_1h": 6,
        "order_id": "9876543210",
        "payment_id": "p_42_00001",
        "reference_number": "234567890126",
        "code_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "is_new": True,
        "customer_name": "Asha Rao",
    }
    pseudo, report = Pseudonymizer().pseudonymize(raw)

    for key in (
        "amount", "amount_int", "merchant_category", "mcc", "fee",
        "risk_score", "velocity_1h", "order_id", "payment_id",
        "reference_number", "code_sha256", "is_new",
    ):
        assert pseudo[key] == raw[key]
        assert type(pseudo[key]) is type(raw[key])

    assert pseudo["customer_name"] != raw["customer_name"]
    assert report.counts == {
        "mobile": 0, "aadhaar": 0, "pan": 0, "upi": 0, "email": 0, "card": 0, "name": 1,
    }


def test_nested_structures_and_tuples():
    raw = {
        "headers": {"X-Customer-Email": "alice@example.com", "X-User-Phone": "+919123456789"},
        "nested": [{"items": [{"customer_name": "Bob Roy", "tags": ["ABCDE1234F"]}]}],
        "pair": ("alice@okicici", 499.0),
    }
    pseudo, report = Pseudonymizer().pseudonymize(raw)

    assert pseudo["headers"]["X-Customer-Email"] != "alice@example.com"
    assert re.fullmatch(r"\+91[6-9]\d{9}", pseudo["headers"]["X-User-Phone"])
    assert pseudo["nested"][0]["items"][0]["customer_name"] != "Bob Roy"
    assert re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", pseudo["nested"][0]["items"][0]["tags"][0])
    assert isinstance(pseudo["pair"], tuple)
    assert pseudo["pair"][0].endswith("@okicici") and pseudo["pair"][0] != "alice@okicici"
    assert pseudo["pair"][1] == 499.0
    assert report.total == 5


def test_collision_detection_in_small_domain():
    # 26 single-letter names mapped to 26 uppercase letters guarantee collisions
    names = [chr(ord("A") + i) for i in range(26)]
    raw = {"names": names}
    pseudo, report = Pseudonymizer(b"collision-seed").pseudonymize(raw)

    assert report.counts["name"] == 26
    assert report.collisions > 0
    assert len(set(pseudo["names"])) == 26


def test_scanner_finds_all_planted_canaries_and_secrets():
    jwt_token = (
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
        "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIn0."
        "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    )
    canaries = {
        "aws_key": "AKIAIOSFODNN7EXAMPLE",
        "jwt": jwt_token,
        "provider_secret": "paysec_9xK2mP7vQ4rT8wZ3nB6cF0jL5sY",
        "aadhaar": "234567890126",
        "pan": "CANRY1234Z",
        "mobile": "+919999000011",
        "upi": "canary.priya@okicici",
        "email": "canary.priya@example.com",
        "marker": "KASAUTI_CANARY_TOKEN_99",
    }
    blob = json.dumps(canaries)
    findings = scan(blob)
    kinds = {f.kind for f in findings}

    assert {
        "aws_access_key", "jwt", "high_entropy_token",
        "aadhaar", "pan", "mobile", "upi", "email", "canary_marker",
    } <= kinds
    assert should_drop(blob) is True
    assert shannon_entropy(canaries["provider_secret"]) >= 4.15


def test_scanner_reports_zero_on_pseudonymized_output():
    pii_canaries = {
        "event": {
            "customer_name": "CANARY_PRIYA_NAIR",
            "card_number": "4111-1111-1111-1111",
            "aadhaar": "234567890126",
            "pan": "CANRY1234Z",
            "mobile": "+919999000011",
            "upi": "canary_priya@okicici",
            "email": "canary_priya@example.com",
            "amount": 499.0,
            "merchant_category": "5411",
        },
        "headers": {
            "X-Customer-Email": "canary_priya@example.com",
            "X-User-Phone": "+919999000011",
        },
        "logs": ["Exception for canary_priya@example.com PAN CANRY1234Z"],
    }
    planted_markers = [
        "CANARY_PRIYA_NAIR",
        "4111-1111-1111-1111",
        "234567890126",
        "CANRY1234Z",
        "+919999000011",
        "canary_priya@okicici",
        "canary_priya@example.com",
    ]
    raw_blob = json.dumps(pii_canaries)
    assert len(scan_canaries(raw_blob, markers=planted_markers)) >= len(planted_markers)

    pseudo, _ = Pseudonymizer().pseudonymize(pii_canaries)
    pseudo_blob = json.dumps(pseudo)
    # Zero planted canary markers or secrets remain after pseudonymization
    assert scan_canaries(pseudo_blob, markers=planted_markers) == []

    # Unredacted credential secret in a capsule is flagged for write-time drop
    leaked_secret_capsule = json.dumps({"event": pseudo["event"], "env_leak": "AKIAIOSFODNN7EXAMPLE"})
    assert should_drop(leaked_secret_capsule) is True

    # Capsule with name/card + business fields has zero full-scan hits after pseudonymization
    card_capsule = {
        "amount": 499.0,
        "merchant_category": "5411",
        "customer_name": "CANARY_USER_01",
        "card_number": "4111111111111111",
    }
    pseudo_card, _ = Pseudonymizer().pseudonymize(card_capsule)
    pseudo_card_blob = json.dumps(pseudo_card)
    assert scan(pseudo_card_blob, markers=["CANARY_USER_01", "4111111111111111"]) == []
    assert should_drop(pseudo_card_blob) is False


def test_scanner_no_false_positive_on_normal_payment_json():
    normal = '{"amount": 499.0, "merchant_category": "5411"}'
    assert scan(normal) == []
    assert should_drop(normal) is False

    capsule_like = json.dumps({
        "capsule_id": "cap_01JFX9K2M4N6P8Q0R2S4T6V8",
        "kind": "sample",
        "request_class": "score_payment:upi_collect",
        "recorded_at": "2026-12-17T10:31:07Z",
        "code": {
            "function": "arn:aws:lambda:ap-south-1:456789012345:function:score_payment",
            "version": "17",
            "code_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        },
        "config_reads": [
            {"profile": "risk-features", "version": 42, "paths": ["device_rules.new_device.velocity_limit_per_hour"]}
        ],
        "event": {
            "payment_id": "p_42_00001",
            "channel": "upi_collect",
            "merchant_category": "5411",
            "amount": 499.0,
            "kyc_status": "VERIFIED",
            "device": {"is_new": False, "txn_count": 42},
            "velocity_1h": 2,
        },
        "draws": {"uuid": ["550e8400-e29b-41d4-a716-446655440000"]},
        "pseudonymization": {"scheme": "hmac-shape-v1", "key": "discarded"},
    })
    assert scan(capsule_like) == []
    assert should_drop(capsule_like) is False
    parsed = json.loads(capsule_like)
    pseudo_cap, cap_report = Pseudonymizer().pseudonymize(parsed)
    assert pseudo_cap == parsed
    assert cap_report.total == 0

    for req in chillar_data.traffic(200):
        blob = json.dumps(req)
        assert scan(blob) == []
        assert should_drop(blob) is False


def test_scanner_catches_secret_in_query_string_and_mobile_with_country_prefix():
    blob = "https://api.example.com/pay?secret=paysec_9xK2mP7vQ4rT8wZ3nB6cF0jL5sY"
    findings = scan(blob)
    assert any(f.kind == "high_entropy_token" and f.match.startswith("paysec_") for f in findings)

    pseudo, report = Pseudonymizer().pseudonymize({"mobile": "919876543210"})
    assert re.fullmatch(r"91[6-9]\d{9}", pseudo["mobile"])
    assert report.counts["mobile"] == 1
