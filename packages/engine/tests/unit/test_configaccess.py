from io import BytesIO

import pytest

from kasauti import configaccess


def _agent_response(monkeypatch, body, headers=None):
    def open_response(*args, **kwargs):
        response = BytesIO(body)
        response.headers = headers or {}
        return response

    monkeypatch.setattr(configaccess.urllib.request, "urlopen", open_response)


@pytest.mark.parametrize("headers", [{}, {"Configuration-Version": ""}])
def test_records_version_by_exact_served_digest(monkeypatch, headers):
    body = b'{"enabled": true}\n'
    digest = configaccess.content_digest(body)
    _agent_response(monkeypatch, body, headers)

    with configaccess.capture_config_reads({"risk-features": {digest: 43}}) as reads:
        assert configaccess.get_config("risk-features") == {"enabled": True}

    assert reads == [{"profile": "risk-features", "version": 43, "digest": digest}]


@pytest.mark.parametrize("idx", [None, {"other-profile": {}}, {"risk-features": {}}])
def test_unknown_version_still_records_digest(monkeypatch, idx):
    body = b'{"enabled":true}'
    _agent_response(monkeypatch, body)

    with configaccess.capture_config_reads(idx) as reads:
        configaccess.get_config("risk-features")

    assert reads == [{"profile": "risk-features", "version": None, "digest": configaccess.content_digest(body)}]


def test_digest_lookup_never_normalizes_or_crosses_profiles(monkeypatch):
    body = b'{"enabled":true}'
    digest = configaccess.content_digest(body)
    _agent_response(monkeypatch, body)
    index = {
        "risk-features": {configaccess.content_digest(b'{"enabled": true}'): 43},
        "pricing": {digest: 42},
    }

    with configaccess.capture_config_reads(index) as reads:
        configaccess.get_config("risk-features")
        configaccess.get_config("pricing")

    assert [read["version"] for read in reads] == [None, 42]


def test_version_header_wins_and_first_read_is_retained(monkeypatch):
    body = b'{"x":1}'
    digest = configaccess.content_digest(body)
    _agent_response(monkeypatch, body, {"Configuration-Version": "42"})

    with configaccess.capture_config_reads({"risk-features": {digest: 43}}) as reads:
        configaccess.get_config("risk-features")
        _agent_response(monkeypatch, b'{"x":2}', {"Configuration-Version": "44"})
        assert configaccess.get_config("risk-features") == {"x": 2}

    assert reads == [{"profile": "risk-features", "version": "42", "digest": digest}]


def test_nested_capture_and_overrides_restore_the_outer_context(monkeypatch):
    body = b'{"source":"agent"}'
    digest = configaccess.content_digest(body)
    _agent_response(monkeypatch, body)

    with configaccess.capture_config_reads({"risk-features": {digest: 43}}) as outer:
        with pytest.raises(RuntimeError), configaccess.capture_config_reads() as inner:
            configaccess.get_config("risk-features")
            raise RuntimeError("handler failed")
        with configaccess.config_override({"risk-features": {"version": 44, "data": {"source": "replay"}}}) as replay:
            assert configaccess.get_config("risk-features") == {"source": "replay"}
        assert configaccess.get_config("risk-features") == {"source": "agent"}

    assert inner == [{"profile": "risk-features", "version": None, "digest": digest}]
    assert replay == [{"profile": "risk-features", "version": 44, "digest": None}]
    assert outer == [{"profile": "risk-features", "version": 43, "digest": digest}]
