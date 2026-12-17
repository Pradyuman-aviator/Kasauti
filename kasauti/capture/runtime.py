"""Request-local clock, UUID, and randomness boundaries for synthetic replay."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from random import random
from time import time
from typing import Any, TypeVar
from uuid import UUID, uuid4

from kasauti.capture.tape import TapeRecorder, TapeReplay

_Result = TypeVar("_Result")
_active_tape: ContextVar[TapeRecorder | TapeReplay | None] = ContextVar("active_runtime_tape", default=None)


@contextmanager
def runtime_tape(tape: TapeRecorder | TapeReplay) -> Iterator[None]:
    """Apply a tape to the current context, restoring the enclosing scope."""
    token = _active_tape.set(tape)
    try:
        yield
    finally:
        _active_tape.reset(token)


def _call(operation: str, invoke: Callable[[], _Result]) -> Any:
    tape = _active_tape.get()
    if isinstance(tape, TapeReplay):
        return tape.call(operation, [])
    if isinstance(tape, TapeRecorder):
        return tape.call(operation, [], invoke)
    return invoke()


def clock_time() -> float:
    return _call("time.time", time)


def random_float() -> float:
    return _call("random.random", random)


def new_uuid() -> UUID:
    return UUID(_call("uuid.uuid4", lambda: str(uuid4())))
