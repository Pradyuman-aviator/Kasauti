import copy

import pytest

from kasauti.capture.privacy import pseudonymize_payload

KEY = b"a" * 32


def test_pseudonymization_preserves_structure_replay_fields_and_id_links():
    payload = {
        "payment_id": "p_original",
        "merchant_category": "5411",
        "velocity_1h": 6,
        "device": {"is_new": True},
        "responses": [{"quote_id": "q_p_original", "payment_id": "p_original"}],
    }
    original = copy.deepcopy(payload)

    result = pseudonymize_payload(payload, key=KEY)

    assert payload == original
    assert result.keys() == payload.keys()
    assert result["payment_id"] != payload["payment_id"]
    assert result["merchant_category"] == "5411"
    assert result["velocity_1h"] == 6
    assert result["device"] == {"is_new": True}
    assert result["responses"][0]["quote_id"] == "q_" + result["payment_id"]
    assert result["responses"][0]["payment_id"] == result["payment_id"]
    assert result == pseudonymize_payload(payload, key=KEY)


def test_pseudonyms_are_separate_for_different_keys_and_identifier_kinds():
    payload = {"payment_id": "same", "merchant_id": "same"}

    result = pseudonymize_payload(payload, key=KEY)

    assert result["payment_id"] != result["merchant_id"]
    assert result["payment_id"] != pseudonymize_payload(payload, key=b"b" * 32)["payment_id"]


def test_extra_identifier_fields_support_nested_lists_nulls_and_unicode():
    payload = {"account_ids": ["₹123", ["₹123", None]], "other": ["₹123"]}

    result = pseudonymize_payload(payload, key=KEY, extra_identifier_fields={"account_ids"})

    first, nested = result["account_ids"]
    assert first != "₹123"
    assert nested == [first, None]
    assert result["other"] == ["₹123"]


@pytest.mark.parametrize("value", [0, False, {"raw": "identifier"}, [None, 12]])
def test_selected_identifier_fields_reject_unsupported_value_types(value):
    with pytest.raises(TypeError, match="merchant_id"):
        pseudonymize_payload({"merchant_id": value}, key=KEY)


def test_short_key_and_bare_field_name_are_rejected():
    with pytest.raises(ValueError, match="at least 32 bytes"):
        pseudonymize_payload({"payment_id": "original"}, key=b"short")
    with pytest.raises(TypeError, match="collection"):
        pseudonymize_payload({}, key=KEY, extra_identifier_fields="account_id")
