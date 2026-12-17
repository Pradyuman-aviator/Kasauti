"""Record and replay AWS SDK calls through botocore's event hooks (#5).

`install()` patches `botocore.session.Session.create_client` so every client
made afterwards (boto3 included) carries three handlers:

* `before-parameter-build` keeps a JSON-safe copy of the caller's parameters;
* `before-call` answers from the active TapeReplay, so the request is never
  signed or sent; with no tape, or a TapeRecorder, it lets the call proceed;
* `after-call` / `after-call-error` append what came back to a TapeRecorder.

AWS error responses are recorded as responses (status plus parsed body), so a
replayed call raises the same botocore ClientError subclass. Transport errors
are recorded by type and replay as RecordedCallError. A call with no matching
tape entry raises TapeMiss: replay never falls through to the network.

Values that are not JSON (datetime, bytes, streaming bodies) are tagged on the
way in and rebuilt on the way out.
"""

from __future__ import annotations

import base64
import datetime as dt
import io
from typing import Any

from botocore.response import StreamingBody
from botocore.session import Session

from kasauti.capture.runtime import _active_tape
from kasauti.capture.tape import TapeRecorder, TapeReplay

_PARAMS_KEY = "kasauti_params"
_DROP_METADATA = ("HTTPHeaders", "RetryAttempts", "RequestId", "HostId")
_installed = False
_original_create_client = Session.create_client


def to_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): to_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json(v) for v in value]
    if isinstance(value, dt.datetime):
        return {"__datetime__": value.isoformat()}
    if isinstance(value, (bytes, bytearray)):
        return {"__bytes__": base64.b64encode(bytes(value)).decode()}
    if isinstance(value, StreamingBody):
        data = value.read()
        return {"__stream__": base64.b64encode(data).decode()}
    if isinstance(value, float) and value != value:  # NaN is not JSON
        return {"__float__": "nan"}
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "read"):
        return {"__unencodable__": type(value).__name__}
    return {"__repr__": repr(value)}


def from_json(value: Any) -> Any:
    if isinstance(value, list):
        return [from_json(v) for v in value]
    if not isinstance(value, dict):
        return value
    if len(value) == 1:
        (key, inner), = value.items()
        if key == "__datetime__":
            return dt.datetime.fromisoformat(inner)
        if key == "__bytes__":
            return base64.b64decode(inner)
        if key == "__stream__":
            raw = base64.b64decode(inner)
            return StreamingBody(io.BytesIO(raw), len(raw))
        if key == "__float__":
            return float(inner)
    return {k: from_json(v) for k, v in value.items()}


def _operation(model: Any) -> str:
    service = model.service_model.service_id.hyphenize()
    return f"aws.{service}.{model.name}"


def _arguments(context: dict) -> Any:
    return context.get(_PARAMS_KEY, {})


def _strip_metadata(parsed: dict) -> dict:
    meta = parsed.get("ResponseMetadata")
    if isinstance(meta, dict):
        parsed = dict(parsed)
        parsed["ResponseMetadata"] = {k: v for k, v in meta.items() if k not in _DROP_METADATA}
    return parsed


class _ReplayedHTTP:
    """The parts of botocore's AWSResponse that _make_api_call reads."""

    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        self.headers: dict[str, str] = {}
        self.content = b""
        self.raw = None


def _keep_params(params: Any, context: dict, **_: Any) -> None:
    if isinstance(_active_tape.get(), (TapeRecorder, TapeReplay)):
        context[_PARAMS_KEY] = to_json(params)


def _before_call(model: Any, context: dict, **_: Any) -> Any:
    tape = _active_tape.get()
    if not isinstance(tape, TapeReplay):
        return None
    recorded = tape.call(_operation(model), _arguments(context))  # TapeMiss / RecordedCallError propagate
    status = int(recorded["status"])
    parsed = from_json(recorded["parsed"])
    parsed.setdefault("ResponseMetadata", {})["HTTPStatusCode"] = status
    return _ReplayedHTTP(status), parsed


def _after_call(http_response: Any, parsed: dict, model: Any, context: dict, **_: Any) -> None:
    tape = _active_tape.get()
    if not isinstance(tape, TapeRecorder) or isinstance(http_response, _ReplayedHTTP):
        return
    status = int(getattr(http_response, "status_code", 200))
    body = to_json(_strip_metadata(parsed))
    if isinstance(parsed.get("Body"), StreamingBody):
        # to_json drained the stream: hand the caller a fresh one over the same bytes
        parsed["Body"] = from_json(body["Body"])
    tape.record(_operation(model), _arguments(context), {"status": status, "parsed": body})


def _after_call_error(exception: Exception, context: dict, event_name: str, **_: Any) -> None:
    tape = _active_tape.get()
    if not isinstance(tape, TapeRecorder):
        return
    # event_name is "after-call-error.<service-id>.<Operation>"; botocore passes no model here
    _, service, operation = event_name.split(".", 2)
    kind = type(exception)
    tape.record(f"aws.{service}.{operation}", _arguments(context), error_type=f"{kind.__module__}.{kind.__qualname__}")


def instrument_client(client: Any) -> Any:
    events = client.meta.events
    events.register("before-parameter-build", _keep_params, unique_id="kasauti-keep-params")
    events.register_first("before-call", _before_call, unique_id="kasauti-before-call")
    events.register_last("after-call", _after_call, unique_id="kasauti-after-call")
    events.register_last("after-call-error", _after_call_error, unique_id="kasauti-after-call-error")
    return client


def _create_client(self: Session, *args: Any, **kwargs: Any) -> Any:
    return instrument_client(_original_create_client(self, *args, **kwargs))


def install() -> None:
    """Instrument every botocore client created from now on. Idempotent."""
    global _installed
    if not _installed:
        Session.create_client = _create_client
        _installed = True


def uninstall() -> None:
    global _installed
    Session.create_client = _original_create_client
    _installed = False
