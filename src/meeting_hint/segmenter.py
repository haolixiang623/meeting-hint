"""Buffer newly recognized text and emit chunks on an interval."""

from __future__ import annotations

import time
from dataclasses import dataclass


@dataclass
class Segment:
    seq: int
    text: str
    emitted_at: float
    is_final: bool = False


class Segmenter:
    """Accumulate text; flush when interval elapsed or on force (stop)."""

    def __init__(self, interval_sec: float = 25.0) -> None:
        self.interval_sec = interval_sec
        self._buf: list[str] = []
        self._seq = 0
        self._last_flush = time.monotonic()
        self._paused = False

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False
        self._last_flush = time.monotonic()

    def append(self, text: str) -> None:
        if self._paused:
            return
        t = text.strip()
        if t:
            self._buf.append(t)

    def pending_text(self) -> str:
        return "".join(self._buf).strip()

    def should_flush(self, now: float | None = None) -> bool:
        if self._paused:
            return False
        if not self._buf:
            return False
        now = time.monotonic() if now is None else now
        return (now - self._last_flush) >= self.interval_sec

    def flush(self, *, is_final: bool = False, now: float | None = None) -> Segment | None:
        # While paused, only an explicit final flush (session stop) may emit.
        if self._paused and not is_final:
            return None
        text = self.pending_text()
        if not text:
            if is_final:
                self._last_flush = time.monotonic() if now is None else now
            return None
        self._seq += 1
        seg = Segment(
            seq=self._seq,
            text=text,
            emitted_at=time.time(),
            is_final=is_final,
        )
        self._buf.clear()
        self._last_flush = time.monotonic() if now is None else now
        return seg
