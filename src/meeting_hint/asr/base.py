"""ASR engine interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterator


@dataclass
class TranscriptEvent:
    text: str
    is_partial: bool = False
    track: str = "mixed"  # mixed | system | mic
    t0: float | None = None
    t1: float | None = None


class AsrEngine(ABC):
    @abstractmethod
    def feed_pcm(self, pcm_s16le: bytes, sample_rate: int = 16000) -> list[TranscriptEvent]:
        """Feed raw PCM and return any newly available transcript pieces."""

    @abstractmethod
    def finish(self) -> list[TranscriptEvent]:
        """Flush remaining audio / decoder state."""

    def transcribe_file(self, path: str) -> Iterator[TranscriptEvent]:
        """Optional helper for offline file tests. Default: not implemented."""
        raise NotImplementedError
