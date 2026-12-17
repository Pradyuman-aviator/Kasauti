"""Service I/O seam: tables and downstream calls go through here.

In AWS the capture layer records boto3 calls through botocore event hooks
(kasauti/capture/botocore_hook.py, #5); raw urllib3 traffic is not taped.
For the demo services we route the same calls through this module so replay
can serve them from an isolated state store (§7.12) and inject deterministic
faults (§7.13). Attempt counts are recorded per dependency.
"""

from __future__ import annotations

import contextvars
import copy
import time
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from kasauti.sequences.store import Store, Table


class DependencyTimeout(Exception):
    pass


class DependencyThrottled(Exception):
    pass


class DependencyUnavailable(Exception):
    pass


@dataclass
class IOContext:
    store: Store
    faults: Any = None                       # FaultPlan or None
    attempts: Counter = field(default_factory=Counter)
    clock_ms: int = 0
    request_id: str = ""
    failed_dependencies: set[str] = field(default_factory=set)


_ctx: contextvars.ContextVar[IOContext | None] = contextvars.ContextVar("kasauti_io", default=None)


_real_sleep = time.sleep


def _tape_sleep(seconds: float) -> None:
    """time.sleep inside a replay advances the tape clock instead of waiting (§7.13)."""
    ctx = _ctx.get()
    if ctx is None:
        _real_sleep(seconds)
    else:
        ctx.clock_ms += max(0, round(seconds * 1000))


@contextmanager
def io_context(ctx: IOContext) -> Iterator[IOContext]:
    time.sleep = _tape_sleep  # installed once; outside a replay it is the real sleep
    tok = _ctx.set(ctx)
    try:
        yield ctx
    finally:
        _ctx.reset(tok)


def current() -> IOContext:
    ctx = _ctx.get()
    if ctx is None:  # pragma: no cover - AWS path uses boto3 directly
        raise RuntimeError("no I/O context: in AWS the services use boto3, captured by the capture layer")
    return ctx


def table(name: str) -> Table:
    return current().store.table(name)


def call(dependency: str, fn: Callable[[], Any], timeout_ms: int = 800) -> Any:
    """One attempt at a downstream call. Faults come from the active fault plan."""
    ctx = current()
    ctx.attempts[dependency] += 1
    if ctx.faults is not None:
        fault = ctx.faults.fault_for(dependency, ctx.attempts[dependency], request_id=ctx.request_id)
        if fault == "timeout":
            ctx.clock_ms += timeout_ms
            ctx.failed_dependencies.add(dependency)
            raise DependencyTimeout(dependency)
        if fault == "throttling":
            ctx.failed_dependencies.add(dependency)
            raise DependencyThrottled(dependency)
        if fault in ("partial_outage", "5xx"):
            ctx.failed_dependencies.add(dependency)
            raise DependencyUnavailable(dependency)
        if fault == "stale":
            ctx.failed_dependencies.discard(dependency)
            return copy.deepcopy(ctx.faults.response)
        if fault == "duplicate":
            fn()
    result = fn()
    ctx.failed_dependencies.discard(dependency)
    return result


def sleep_ms(ms: int) -> None:
    """Backoff sleeps advance the tape clock; nothing really waits."""
    current().clock_ms += ms
