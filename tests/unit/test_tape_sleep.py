import time

from kasauti import io
from kasauti.sequences.store import Store


def test_time_sleep_advances_the_tape_clock_without_waiting():
    ctx = io.IOContext(Store())
    with io.io_context(ctx):
        t0 = time.perf_counter()
        time.sleep(30)
        time.sleep(0.25)
        assert time.perf_counter() - t0 < 1
    assert ctx.clock_ms == 30250


def test_sleep_outside_a_replay_is_real():
    with io.io_context(io.IOContext(Store())):
        pass
    t0 = time.perf_counter()
    time.sleep(0.05)
    assert time.perf_counter() - t0 >= 0.04
