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


def install_sdk_hooks() -> bool:
    """Route AWS SDK calls through the active tape when botocore is installed (#5)."""
    try:
        from kasauti.capture import botocore_hook
    except ImportError:
        return False
    botocore_hook.install()
    return True


def dependency_call(operation: str, arguments: Any, invoke: Callable[[], _Result]) -> Any:
    """Record or replay an explicitly wrapped, JSON-compatible dependency call."""
    tape = _active_tape.get()
    if isinstance(tape, TapeReplay):
        return tape.call(operation, arguments)
    if isinstance(tape, TapeRecorder):
        return tape.call(operation, arguments, invoke)
    return invoke()


def clock_time() -> float:
    return dependency_call("time.time", [], time)


def random_float() -> float:
    return dependency_call("random.random", [], random)


def new_uuid() -> UUID:
    return UUID(dependency_call("uuid.uuid4", [], lambda: str(uuid4())))
