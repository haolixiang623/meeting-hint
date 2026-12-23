import pytest

from meeting_hint.state import InvalidTransition, State, StateMachine


def test_happy_path():
    sm = StateMachine()
    assert sm.state == State.IDLE
    assert sm.apply("start") == State.RECORDING
    assert sm.apply("pause") == State.PAUSED
    assert sm.apply("resume") == State.RECORDING
    assert sm.apply("stop") == State.STOPPED
    assert sm.apply("start") == State.RECORDING


def test_invalid():
    sm = StateMachine()
    with pytest.raises(InvalidTransition):
        sm.apply("pause")
    sm.apply("start")
    with pytest.raises(InvalidTransition):
        sm.apply("resume")


def test_labels():
    sm = StateMachine()
    assert "空闲" in sm.label_zh()
    sm.apply("start")
    assert sm.label_zh() == "录音中"
