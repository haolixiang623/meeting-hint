"""Recording session state machine (飞书妙记风格：开始 / 暂停 / 继续 / 停止)."""

from __future__ import annotations

from enum import Enum


class State(str, Enum):
    IDLE = "idle"
    RECORDING = "recording"
    PAUSED = "paused"
    STOPPED = "stopped"


class InvalidTransition(Exception):
    pass


# Allowed transitions
_TRANSITIONS: dict[tuple[State, str], State] = {
    (State.IDLE, "start"): State.RECORDING,
    (State.RECORDING, "pause"): State.PAUSED,
    (State.RECORDING, "stop"): State.STOPPED,
    (State.PAUSED, "resume"): State.RECORDING,
    (State.PAUSED, "stop"): State.STOPPED,
    (State.STOPPED, "start"): State.RECORDING,  # new session
}


class StateMachine:
    def __init__(self, initial: State = State.IDLE) -> None:
        self._state = initial

    @property
    def state(self) -> State:
        return self._state

    def can(self, action: str) -> bool:
        return (self._state, action) in _TRANSITIONS

    def apply(self, action: str) -> State:
        key = (self._state, action)
        if key not in _TRANSITIONS:
            raise InvalidTransition(f"cannot {action!r} from {self._state.value}")
        self._state = _TRANSITIONS[key]
        return self._state

    def label_zh(self) -> str:
        return {
            State.IDLE: "空闲",
            State.RECORDING: "录音中",
            State.PAUSED: "已暂停",
            State.STOPPED: "已停止",
        }[self._state]
