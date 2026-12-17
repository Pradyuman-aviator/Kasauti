import pytest

from kasauti.capture.tape import RecordedCallError, TapeMiss, TapeRecorder, TapeReplay


def test_tape_matches_canonical_arguments_and_snapshots_mutable_values():
    recorder = TapeRecorder()
    arguments = {"region": "test", "items": [1]}
    result = {"values": ["first"]}
    assert recorder.call("lookup", arguments, lambda: result) is result
    arguments["items"].append(2)
    result["values"].append("late")

    replay = TapeReplay(recorder.entries)
    assert replay.call("lookup", {"items": [1], "region": "test"}) == {"values": ["first"]}
    replay.assert_consumed()


def test_mismatch_does_not_consume_entry_and_repeated_calls_keep_their_order():
    recorder = TapeRecorder()
    recorder.call("lookup", {"id": 1}, lambda: "first")
    recorder.call("lookup", {"id": 1}, lambda: "second")
    replay = TapeReplay(recorder.entries)

    with pytest.raises(TapeMiss, match="index 0"):
        replay.call("other-operation", {"id": 1})
    with pytest.raises(TapeMiss, match="index 0"):
        replay.call("lookup", {"id": True})
    assert replay.call("lookup", {"id": 1}) == "first"
    with pytest.raises(TapeMiss, match="1 unconsumed"):
        replay.assert_consumed()
    assert replay.call("lookup", {"id": 1}) == "second"
    replay.assert_consumed()
    with pytest.raises(TapeMiss, match="No recorded call remains"):
        replay.call("lookup", {"id": 1})


def test_recorded_error_can_be_replayed_without_retaining_its_message():
    recorder = TapeRecorder()
    original = TimeoutError("sensitive detail")

    def fail():
        raise original

    with pytest.raises(TimeoutError) as raised:
        recorder.call("lookup", None, fail)
    assert raised.value is original

    recorder.call("lookup", None, lambda: None)
    replay = TapeReplay(recorder.entries)
    with pytest.raises(RecordedCallError, match=r"^lookup raised builtins\.TimeoutError during recording$"):
        replay.call("lookup", None)
    assert replay.call("lookup", None) is None
    replay.assert_consumed()


def test_invalid_arguments_do_not_invoke_the_dependency():
    recorder = TapeRecorder()

    def unexpectedly_called():
        pytest.fail("non-JSON call should not run")

    with pytest.raises(ValueError):
        recorder.call("lookup", [float("nan")], unexpectedly_called)
    assert recorder.entries == ()


def test_replay_instances_have_independent_positions():
    recorder = TapeRecorder()
    recorder.call("lookup", None, lambda: [])
    first, second = TapeReplay(recorder.entries), TapeReplay(recorder.entries)

    value = first.call("lookup", None)
    value.append("local change")
    assert second.call("lookup", None) == []
    first.assert_consumed()
    second.assert_consumed()
