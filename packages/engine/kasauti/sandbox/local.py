"""Fork-per-request replay for synthetic inputs on Linux."""

from __future__ import annotations

import json
import math
import os
import select
import signal
import socket
import sys
import time
from collections.abc import Callable
from contextlib import suppress
from typing import Any, NoReturn

from kasauti.capture.runtime import install_sdk_hooks, runtime_tape
from kasauti.capture.tape import TapeEntry, TapeMiss, TapeReplay
from kasauti.sandbox.iam import AWS_CREDENTIAL_ENV, AWS_CREDENTIAL_FILES
from kasauti.verify.local_replay import Behaviour, Handler, run_one

install_sdk_hooks()  # boto3 clients made from here on read and write the active tape


class SandboxChildError(RuntimeError):
    """The child did not produce a usable replay result."""


class SandboxTimeout(SandboxChildError):
    """The child exceeded its wall-clock deadline."""


class SandboxOutputLimit(SandboxChildError):
    """The replay result exceeded the transport's byte limit."""


def _deny_network(*args: Any, **kwargs: Any) -> NoReturn:
    raise TapeMiss("Replay attempted to use the network")


def _child_result(replay: Callable[[], Behaviour], memory_bytes: int, output_bytes: int) -> bytes:
    import resource

    _, hard_limit = resource.getrlimit(resource.RLIMIT_AS)
    limit = memory_bytes if hard_limit == resource.RLIM_INFINITY else min(memory_bytes, hard_limit)
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    for name in AWS_CREDENTIAL_ENV:
        os.environ.pop(name, None)
    for name in AWS_CREDENTIAL_FILES:
        os.environ[name] = os.devnull
    os.environ["AWS_EC2_METADATA_DISABLED"] = "true"
    socket.socket.__init__ = _deny_network
    for name in ("getaddrinfo", "getnameinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr"):
        setattr(socket, name, _deny_network)
    payload = json.dumps(replay().to_json(), allow_nan=False).encode()
    if len(payload) > output_bytes:
        return b"O"
    return b"R" + payload


def _child(write_fd: int, replay: Callable[[], Behaviour], memory_bytes: int, output_bytes: int) -> NoReturn:
    try:
        with open(os.devnull, "wb") as null:
            os.dup2(null.fileno(), 1)
            os.dup2(null.fileno(), 2)
        try:
            message = _child_result(replay, memory_bytes, output_bytes)
        except TapeMiss:
            message = b"T"
        except BaseException:
            message = b"E"
        remaining = memoryview(message)
        while remaining:
            remaining = remaining[os.write(write_fd, remaining):]
    finally:
        os._exit(0)


def _read_result(fd: int, deadline: float, output_bytes: int) -> Behaviour:
    parts = bytearray()
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            raise SandboxTimeout("Replay exceeded its wall-clock limit")
        chunk = os.read(fd, min(65536, output_bytes + 2 - len(parts)))
        if not chunk:
            break
        parts.extend(chunk)
        if len(parts) > output_bytes + 1:
            raise SandboxOutputLimit("Replay result exceeded its byte limit")

    if parts == b"O":
        raise SandboxOutputLimit("Replay result exceeded its byte limit")
    if parts == b"T":
        raise TapeMiss("Sandbox replay could not satisfy a dependency call")
    if not parts.startswith(b"R"):
        raise SandboxChildError("Replay child exited without a result")
    result = json.loads(parts[1:])
    return Behaviour(result["status"], result["body"], result["outcome"]["exception"], result["config_reads"])


def replay_one(
    handler: Handler,
    request: dict[str, Any],
    snapshot: dict[str, Any],
    *,
    tape: tuple[TapeEntry, ...] = (),
    timeout: float = 2,
    memory_bytes: int = 512 * 1024 * 1024,
    output_bytes: int = 1024 * 1024,
) -> Behaviour:
    """Run a synthetic request in a Linux child and collect its bounded result."""
    if sys.platform != "linux":
        raise RuntimeError("Fork replay requires Linux")
    if not math.isfinite(timeout) or min(timeout, memory_bytes, output_bytes) <= 0:
        raise ValueError("Replay limits must be positive and finite")

    def run() -> Behaviour:
        replay = TapeReplay(tape)
        with runtime_tape(replay):
            result = run_one(handler, request, snapshot)
        replay.assert_consumed()
        return result

    deadline = time.monotonic() + timeout
    read_fd, write_fd = os.pipe()
    try:
        pid = os.fork()
    except OSError:
        os.close(read_fd)
        os.close(write_fd)
        raise
    if pid == 0:
        os.close(read_fd)
        _child(write_fd, run, memory_bytes, output_bytes)
    os.close(write_fd)
    try:
        return _read_result(read_fd, deadline, output_bytes)
    finally:
        os.close(read_fd)
        with suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
