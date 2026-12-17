"""Ordered dependency tapes for explicit calls with JSON inputs and outputs.

Use a separate recorder or replayer for each scope, such as initialization or
one request. Callers are responsible for providing synthetic or sanitized data.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, TypeVar

_Result = TypeVar("_Result")


def _encode(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True)
class TapeEntry:
    operation: str
    arguments: str
    result: str | None
    error_type: str | None = None


class TapeMiss(RuntimeError):
    """Replay could not match the next recorded call or finish the tape."""


class RecordedCallError(RuntimeError):
    """A dependency call raised an exception during recording."""

    def __init__(self, operation: str, error_type: str) -> None:
        self.operation = operation
        self.error_type = error_type
        super().__init__(f"{operation} raised {error_type} during recording")


class TapeRecorder:
    def __init__(self) -> None:
        self._entries: list[TapeEntry] = []

    @property
    def entries(self) -> tuple[TapeEntry, ...]:
        return tuple(self._entries)

    def call(self, operation: str, arguments: Any, invoke: Callable[[], _Result]) -> _Result:
        encoded_arguments = _encode(arguments)
        try:
            result = invoke()
        except Exception as exc:
            error_class = type(exc)
            error_type = f"{error_class.__module__}.{error_class.__qualname__}"
            self._entries.append(TapeEntry(operation, encoded_arguments, None, error_type))
            raise
        self._entries.append(TapeEntry(operation, encoded_arguments, _encode(result)))
        return result

    def record(self, operation: str, arguments: Any, result: Any = None, error_type: str | None = None) -> None:
        """Append an entry observed by a hook rather than wrapped by call()."""
        encoded_result = None if error_type is not None else _encode(result)
        self._entries.append(TapeEntry(operation, _encode(arguments), encoded_result, error_type))


class TapeReplay:
    def __init__(self, entries: Iterable[TapeEntry]) -> None:
        self._entries = tuple(entries)
        self._position = 0

    def call(self, operation: str, arguments: Any) -> Any:
        if self._position == len(self._entries):
            raise TapeMiss(f"No recorded call remains for {operation}")
        entry = self._entries[self._position]
        if entry.operation != operation or entry.arguments != _encode(arguments):
            raise TapeMiss(f"Call at index {self._position} did not match recorded operation {entry.operation}")
        self._position += 1
        if entry.error_type is not None:
            raise RecordedCallError(entry.operation, entry.error_type)
        if entry.result is None:
            raise ValueError(f"Missing result for recorded operation {entry.operation}")
        return json.loads(entry.result)

    def assert_consumed(self) -> None:
        remaining = len(self._entries) - self._position
        if remaining:
            raise TapeMiss(f"Replay ended with {remaining} unconsumed calls")
