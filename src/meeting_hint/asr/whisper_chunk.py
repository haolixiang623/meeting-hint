"""Optional chunked file ASR via faster-whisper (not true streaming; for Mac fallback)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from .base import AsrEngine, TranscriptEvent


class WhisperChunkAsr(AsrEngine):
    def __init__(self, model_size: str = "small", language: str = "zh") -> None:
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except ImportError as e:  # pragma: no cover
            raise RuntimeError(
                "未安装 faster-whisper。请执行: pip install 'meeting-hint[whisper]'"
            ) from e
        self._model = WhisperModel(model_size, device="cpu", compute_type="int8")
        self._language = language
        self._buf = bytearray()
        self._sample_rate = 16000
        self._emitted_seconds = 0.0
        self._chunk_sec = 8.0

    def feed_pcm(self, pcm_s16le: bytes, sample_rate: int = 16000) -> list[TranscriptEvent]:
        self._sample_rate = sample_rate
        self._buf.extend(pcm_s16le)
        need = int(self._chunk_sec * sample_rate * 2)
        out: list[TranscriptEvent] = []
        while len(self._buf) >= need:
            chunk = bytes(self._buf[:need])
            del self._buf[:need]
            out.extend(self._decode_pcm(chunk, sample_rate))
            self._emitted_seconds += self._chunk_sec
        return out

    def finish(self) -> list[TranscriptEvent]:
        if not self._buf:
            return []
        chunk = bytes(self._buf)
        self._buf.clear()
        return self._decode_pcm(chunk, self._sample_rate)

    def _decode_pcm(self, pcm: bytes, sample_rate: int) -> list[TranscriptEvent]:
        import numpy as np
        import tempfile
        import wave

        samples = np.frombuffer(pcm, dtype=np.int16)
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            path = f.name
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sample_rate)
            w.writeframes(samples.tobytes())
        try:
            return list(self.transcribe_file(path))
        finally:
            Path(path).unlink(missing_ok=True)

    def transcribe_file(self, path: str) -> Iterator[TranscriptEvent]:
        segments, _info = self._model.transcribe(path, language=self._language, vad_filter=True)
        for seg in segments:
            text = (seg.text or "").strip()
            if text:
                yield TranscriptEvent(text=text, is_partial=False, t0=seg.start, t1=seg.end)
