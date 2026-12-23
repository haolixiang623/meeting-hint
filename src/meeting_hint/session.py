"""Orchestrate start/pause/resume/stop, ASR, segment flush, and webhook push."""

from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass, field
from typing import Callable

from .asr.base import AsrEngine, TranscriptEvent
from .pusher import Pusher
from .segmenter import Segment, Segmenter
from .state import State, StateMachine

log = logging.getLogger(__name__)

OnText = Callable[[str, State], None]
OnPush = Callable[[Segment], None]


@dataclass
class SessionStats:
    events: int = 0
    pushes: int = 0
    chars: int = 0


@dataclass
class Session:
    asr: AsrEngine
    pusher: Pusher | None
    interval_sec: float = 25.0
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    on_text: OnText | None = None
    on_push: OnPush | None = None

    def __post_init__(self) -> None:
        self.sm = StateMachine()
        self.segmenter = Segmenter(interval_sec=self.interval_sec)
        self.transcript_parts: list[str] = []
        self.stats = SessionStats()
        self._lock = threading.RLock()
        self._timer: threading.Timer | None = None

    @property
    def state(self) -> State:
        return self.sm.state

    def start(self) -> State:
        with self._lock:
            self.sm.apply("start")
            self.segmenter = Segmenter(interval_sec=self.interval_sec)
            self.transcript_parts.clear()
            self.session_id = uuid.uuid4().hex[:12]
            self.stats = SessionStats()
            self._arm_timer()
            return self.sm.state

    def pause(self) -> State:
        with self._lock:
            st = self.sm.apply("pause")
            self.segmenter.pause()
            self._cancel_timer()
            return st

    def resume(self) -> State:
        with self._lock:
            st = self.sm.apply("resume")
            self.segmenter.resume()
            self._arm_timer()
            return st

    def stop(self) -> State:
        with self._lock:
            self.sm.apply("stop")
            for ev in self.asr.finish():
                self._ingest_event(ev)
            self._flush(is_final=True)
            self._cancel_timer()
            return self.sm.state

    def feed_pcm(self, pcm_s16le: bytes, sample_rate: int = 16000) -> None:
        with self._lock:
            if self.sm.state != State.RECORDING:
                return
            for ev in self.asr.feed_pcm(pcm_s16le, sample_rate=sample_rate):
                self._ingest_event(ev)
            if self.segmenter.should_flush():
                self._flush(is_final=False)

    def ingest_text(self, text: str) -> None:
        with self._lock:
            if self.sm.state != State.RECORDING:
                return
            self._ingest_event(TranscriptEvent(text=text, is_partial=False))
            if self.segmenter.should_flush():
                self._flush(is_final=False)

    def full_transcript(self) -> str:
        return "".join(self.transcript_parts)

    def _ingest_event(self, ev: TranscriptEvent) -> None:
        text = ev.text.strip()
        if not text:
            return
        self.transcript_parts.append(text)
        self.segmenter.append(text)
        self.stats.events += 1
        self.stats.chars += len(text)
        if self.on_text:
            self.on_text(self.full_transcript(), self.sm.state)

    def _flush(self, *, is_final: bool) -> None:
        seg = self.segmenter.flush(is_final=is_final)
        if seg is None:
            return
        self.stats.pushes += 1
        if self.pusher is not None:
            try:
                self.pusher.push(
                    session_id=self.session_id,
                    segment=seg,
                    state=self.sm.state.value,
                )
            except Exception:
                log.exception("webhook push failed seq=%s", seg.seq)
                raise
        if self.on_push:
            self.on_push(seg)

    def _arm_timer(self) -> None:
        self._cancel_timer()

        def _tick() -> None:
            with self._lock:
                if self.sm.state != State.RECORDING:
                    return
                if self.segmenter.should_flush():
                    try:
                        self._flush(is_final=False)
                    except Exception:
                        log.exception("timer flush failed")
                if self.sm.state == State.RECORDING:
                    self._arm_timer()

        self._timer = threading.Timer(max(0.5, self.interval_sec / 5), _tick)
        self._timer.daemon = True
        self._timer.start()

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None


def run_file_session(
    session: Session,
    wav_path: str,
    *,
    sample_rate: int = 16000,
    realtime: bool = False,
    chunk_ms: int = 200,
) -> SessionStats:
    """Drive a session from a wav file. On Linux this is the primary end-to-end test path."""
    import time

    from .audio.file_source import iter_wav_pcm

    session.start()
    for chunk in iter_wav_pcm(wav_path, chunk_ms=chunk_ms, target_rate=sample_rate):
        if session.state == State.STOPPED:
            break
        session.feed_pcm(chunk, sample_rate=sample_rate)
        if realtime:
            time.sleep(chunk_ms / 1000.0)
    if session.state in (State.RECORDING, State.PAUSED):
        session.stop()
    return session.stats
