import pytest

from demo.chillar_pay import data, price_quote
from kasauti.capture.capsule import capture_synthetic
from kasauti.verify.local_replay import snapshot

KEY = bytes(range(32))


def test_synthetic_capture_replays_sanitized_request_and_reports_sampling():
    first, second = data.traffic(2)
    config = snapshot("pricing", data.pricing_v1(), 1)
    result = capture_synthetic(
        price_quote.handler,
        [("sampled", first), ("sampled", second), ("excluded", second)],
        config,
        limits={"sampled": 1},
        key=KEY,
    )

    assert result.seen_by_stratum == {"sampled": 2, "excluded": 1}
    assert result.captured_by_stratum == {"sampled": 1, "excluded": 0}
    capsule, = result.capsules
    assert capsule.stratum == "sampled"
    assert capsule.request["payment_id"] != first["payment_id"]
    assert capsule.recorded.body["quote_id"] == f"q_{capsule.request['payment_id']}"
    assert capsule.recorded.config_reads[0]["version"] == 1
    assert capsule.replay(price_quote.handler, config) == capsule.recorded


def test_synthetic_capture_rejects_negative_limit():
    with pytest.raises(ValueError, match="nonnegative"):
        capture_synthetic(price_quote.handler, [], {}, limits={"demo": -1}, key=KEY)
