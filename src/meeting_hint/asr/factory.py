from __future__ import annotations

from ..config import AsrConfig
from .base import AsrEngine
from .mock import DEFAULT_SCRIPT, MockAsr


def create_asr(cfg: AsrConfig, *, mock_script_path: str | None = None) -> AsrEngine:
    backend = (cfg.backend or "mock").lower()
    if backend == "mock":
        if mock_script_path:
            return MockAsr(script_path=mock_script_path)
        return MockAsr(script=DEFAULT_SCRIPT)
    if backend == "sherpa":
        from .sherpa_stream import SherpaStreamAsr

        if not cfg.model_dir:
            raise ValueError("asr.backend=sherpa 时必须配置 model_dir")
        return SherpaStreamAsr(cfg.model_dir, language=cfg.language)
    if backend in {"whisper", "whisper_chunk"}:
        from .whisper_chunk import WhisperChunkAsr

        return WhisperChunkAsr(language=cfg.language)
    raise ValueError(f"未知 ASR backend: {backend}")
