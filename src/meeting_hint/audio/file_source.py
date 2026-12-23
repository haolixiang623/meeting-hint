"""Read WAV as PCM chunks for Linux/file-based tests (no live system audio)."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from typing import Iterator


def iter_wav_pcm(
    path: str | Path,
    *,
    chunk_ms: int = 200,
    target_rate: int = 16000,
) -> Iterator[bytes]:
    """Yield mono s16le PCM chunks."""
    with wave.open(str(path), "rb") as w:
        ch = w.getnchannels()
        sw = w.getsampwidth()
        rate = w.getframerate()
        if sw != 2:
            raise ValueError(f"仅支持 16-bit PCM wav，当前 sampwidth={sw}")
        frames_per_chunk = max(1, int(rate * chunk_ms / 1000))
        while True:
            raw = w.readframes(frames_per_chunk)
            if not raw:
                break
            mono = _to_mono_s16le(raw, ch)
            if rate != target_rate:
                mono = _resample_s16le(mono, rate, target_rate)
            yield mono


def synthesize_silence_wav(
    path: str | Path, duration_sec: float = 15.0, sample_rate: int = 16000
) -> Path:
    """Create a silent wav used to drive MockAsr timing in demos."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(duration_sec * sample_rate)
    silence_frame = bytes([0, 0])  # one s16le zero sample
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(silence_frame * n)
    return path



def synthesize_tone_wav(
    path: str | Path,
    duration_sec: float = 15.0,
    sample_rate: int = 16000,
    freq: float = 440.0,
) -> Path:
    """Create a simple tone wav (not speech) for pipeline timing tests."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(duration_sec * sample_rate)
    frames = bytearray()
    for i in range(n):
        val = int(0.2 * 32767 * math.sin(2 * math.pi * freq * (i / sample_rate)))
        frames.extend(struct.pack("<h", val))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(frames)
    return path


def _to_mono_s16le(raw: bytes, channels: int) -> bytes:
    if channels == 1:
        return raw
    out = bytearray()
    frame_size = 2 * channels
    for i in range(0, len(raw), frame_size):
        frame = raw[i : i + frame_size]
        if len(frame) < frame_size:
            break
        acc = 0
        for c in range(channels):
            acc += struct.unpack_from("<h", frame, c * 2)[0]
        acc //= channels
        out.append(struct.pack("<h", acc))
    return bytes(out)


def _resample_s16le(pcm: bytes, src_rate: int, dst_rate: int) -> bytes:
    if src_rate == dst_rate:
        return pcm
    n_src = len(pcm) // 2
    if n_src == 0:
        return b""
    samples = list(struct.unpack(f"<{n_src}h", pcm))
    n_dst = max(1, int(n_src * dst_rate / src_rate))
    out = []
    for i in range(n_dst):
        x = i * (n_src - 1) / max(1, n_dst - 1)
        j = int(x)
        frac = x - j
        a = samples[j]
        b = samples[min(j + 1, n_src - 1)]
        out.append(int(a + (b - a) * frac))
    return struct.pack(f"<{len(out)}h", *out)
