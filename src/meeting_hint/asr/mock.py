"""Deterministic mock ASR for Linux unit/integration tests (no model download)."""

from __future__ import annotations

import json
import wave
from pathlib import Path
from typing import Iterator

from .base import AsrEngine, TranscriptEvent


class MockAsr(AsrEngine):
    """Emits timed Chinese lines from a script, paced by audio duration or wall clock.

    Script file (JSON):
      [{"t": 0.0, "text": "大家好"}, {"t": 2.5, "text": "我们开始讨论进度"}]
    """

    def __init__(self, script: list[dict] | None = None, script_path: str | None = None) -> None:
        if script_path:
            script = json.loads(Path(script_path).read_text(encoding="utf-8"))
        self.script = list(script or [])
        self._cursor = 0
        self._audio_seconds = 0.0
        self._bytes_per_sec = 16000 * 2  # s16le mono

    def feed_pcm(self, pcm_s16le: bytes, sample_rate: int = 16000) -> list[TranscriptEvent]:
        self._bytes_per_sec = sample_rate * 2
        self._audio_seconds += len(pcm_s16le) / float(self._bytes_per_sec)
        return self._emit_upto(self._audio_seconds)

    def finish(self) -> list[TranscriptEvent]:
        # emit everything remaining
        out: list[TranscriptEvent] = []
        while self._cursor < len(self.script):
            item = self.script[self._cursor]
            self._cursor += 1
            out.append(TranscriptEvent(text=str(item["text"]), is_partial=False))
        return out

    def _emit_upto(self, t: float) -> list[TranscriptEvent]:
        out: list[TranscriptEvent] = []
        while self._cursor < len(self.script):
            item = self.script[self._cursor]
            if float(item.get("t", 0)) > t:
                break
            self._cursor += 1
            out.append(TranscriptEvent(text=str(item["text"]), is_partial=False, t0=float(item.get("t", 0))))
        return out

    def transcribe_file(self, path: str) -> Iterator[TranscriptEvent]:
        # Advance by file duration so all lines with t <= duration are emitted.
        duration = _wav_duration(path)
        self._audio_seconds = duration
        for ev in self._emit_upto(duration):
            yield ev
        for ev in self.finish():
            yield ev


def _wav_duration(path: str) -> float:
    p = Path(path)
    if p.suffix.lower() == ".wav":
        with wave.open(str(p), "rb") as w:
            return w.getnframes() / float(w.getframerate())
    # non-wav: pretend 10s so script lines with t<=10 fire
    return 10.0


DEFAULT_SCRIPT = [
    {"t": 0.5, "text": "大家好，我们开始今天的讨论。"},
    {"t": 3.0, "text": "先同步一下项目进度。"},
    {"t": 6.0, "text": "目前接口联调已经完成百分之八十。"},
    {"t": 9.0, "text": "风险主要在第三方依赖的交付时间。"},
    {"t": 12.0, "text": "需要确认下周的验收标准。"},
]
