"""Optional sherpa-onnx streaming Chinese ASR.

Install: pip install 'meeting-hint[sherpa]'
Download a Chinese streaming model into model_dir, then set asr.backend=sherpa.
"""

from __future__ import annotations

from pathlib import Path

from .base import AsrEngine, TranscriptEvent


class SherpaStreamAsr(AsrEngine):
    def __init__(self, model_dir: str, language: str = "zh") -> None:
        try:
            import sherpa_onnx  # type: ignore
        except ImportError as e:  # pragma: no cover
            raise RuntimeError(
                "未安装 sherpa-onnx。请执行: pip install 'meeting-hint[sherpa]'"
            ) from e

        root = Path(model_dir).expanduser()
        if not root.is_dir():
            raise FileNotFoundError(f"ASR model_dir 不存在: {root}")

        # Convention: zipformer transducer files under model_dir
        # See sherpa-onnx pretrained models docs for Chinese streaming.
        encoder = _first(root, ["encoder.onnx", "encoder*.onnx"])
        decoder = _first(root, ["decoder.onnx", "decoder*.onnx"])
        joiner = _first(root, ["joiner.onnx", "joiner*.onnx"])
        tokens = _first(root, ["tokens.txt"])

        self._sherpa = sherpa_onnx
        recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=str(tokens),
            encoder=str(encoder),
            decoder=str(decoder),
            joiner=str(joiner),
            num_threads=2,
            sample_rate=16000,
            feature_dim=80,
            decoding_method="greedy_search",
            provider="cpu",
        )
        self._recognizer = recognizer
        self._stream = recognizer.create_stream()
        self._last = ""
        self._language = language

    def feed_pcm(self, pcm_s16le: bytes, sample_rate: int = 16000) -> list[TranscriptEvent]:
        import numpy as np

        samples = np.frombuffer(pcm_s16le, dtype=np.int16).astype(np.float32) / 32768.0
        if sample_rate != 16000:
            # naive resample note: production should use proper resampler
            ratio = 16000 / sample_rate
            idx = (np.arange(int(len(samples) * ratio)) / ratio).astype(int)
            samples = samples[idx]
        self._stream.accept_waveform(16000, samples)
        out: list[TranscriptEvent] = []
        while self._recognizer.is_ready(self._stream):
            self._recognizer.decode_stream(self._stream)
        text = self._recognizer.get_result(self._stream).strip()
        if text and text != self._last:
            # emit only the delta if possible
            delta = text[len(self._last) :] if text.startswith(self._last) else text
            self._last = text
            if delta.strip():
                out.append(TranscriptEvent(text=delta, is_partial=True))
        return out

    def finish(self) -> list[TranscriptEvent]:
        import numpy as np

        tail = np.zeros(int(16000 * 0.5), dtype=np.float32)
        self._stream.accept_waveform(16000, tail)
        self._stream.input_finished()
        while self._recognizer.is_ready(self._stream):
            self._recognizer.decode_stream(self._stream)
        text = self._recognizer.get_result(self._stream).strip()
        out: list[TranscriptEvent] = []
        if text and text != self._last:
            delta = text[len(self._last) :] if text.startswith(self._last) else text
            if delta.strip():
                out.append(TranscriptEvent(text=delta, is_partial=False))
        self._last = text
        return out


def _first(root: Path, patterns: list[str]) -> Path:
    for pat in patterns:
        hits = sorted(root.glob(pat))
        if hits:
            return hits[0]
    raise FileNotFoundError(f"在 {root} 下找不到 {patterns}")
