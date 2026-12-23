"""Load config from TOML file and environment variables. Secrets never go in the repo."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore


@dataclass
class PushConfig:
    url: str = ""
    token: str = ""
    interval_sec: float = 25.0
    target: str = "meeting-hint-bot"


@dataclass
class AsrConfig:
    backend: str = "mock"
    model_dir: str = ""
    language: str = "zh"


@dataclass
class AudioConfig:
    sample_rate: int = 16000
    test_wav: str = ""


@dataclass
class AppConfig:
    push: PushConfig = field(default_factory=PushConfig)
    asr: AsrConfig = field(default_factory=AsrConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    frontend: str = "cli"

    def require_push(self) -> None:
        if not self.push.url:
            raise ValueError(
                "未配置推送 URL。请设置 MEETING_HINT_WEBHOOK_URL，"
                "或在 config.toml 的 [push].url 中填写。"
            )


def _candidate_paths() -> list[Path]:
    paths: list[Path] = []
    env = os.environ.get("MEETING_HINT_CONFIG")
    if env:
        paths.append(Path(env).expanduser())
    paths.append(Path.cwd() / "config.toml")
    paths.append(Path.home() / ".config" / "meeting-hint" / "config.toml")
    return paths


def load_config(path: str | Path | None = None) -> AppConfig:
    cfg = AppConfig()
    file_path: Path | None = Path(path).expanduser() if path else None
    if file_path is None:
        for p in _candidate_paths():
            if p.is_file():
                file_path = p
                break
    if file_path and file_path.is_file():
        data = tomllib.loads(file_path.read_text(encoding="utf-8"))
        push = data.get("push") or {}
        asr = data.get("asr") or {}
        audio = data.get("audio") or {}
        ui = data.get("ui") or {}
        cfg.push = PushConfig(
            url=str(push.get("url") or ""),
            token=str(push.get("token") or ""),
            interval_sec=float(push.get("interval_sec") or 25),
            target=str(push.get("target") or "meeting-hint-bot"),
        )
        cfg.asr = AsrConfig(
            backend=str(asr.get("backend") or "mock"),
            model_dir=str(asr.get("model_dir") or ""),
            language=str(asr.get("language") or "zh"),
        )
        cfg.audio = AudioConfig(
            sample_rate=int(audio.get("sample_rate") or 16000),
            test_wav=str(audio.get("test_wav") or ""),
        )
        cfg.frontend = str(ui.get("frontend") or "cli")

    # Environment overrides (preferred for secrets)
    if os.environ.get("MEETING_HINT_WEBHOOK_URL"):
        cfg.push.url = os.environ["MEETING_HINT_WEBHOOK_URL"]
    if os.environ.get("MEETING_HINT_WEBHOOK_TOKEN") is not None:
        cfg.push.token = os.environ["MEETING_HINT_WEBHOOK_TOKEN"]
    if os.environ.get("MEETING_HINT_PUSH_INTERVAL_SEC"):
        cfg.push.interval_sec = float(os.environ["MEETING_HINT_PUSH_INTERVAL_SEC"])
    if os.environ.get("MEETING_HINT_TARGET"):
        cfg.push.target = os.environ["MEETING_HINT_TARGET"]
    if os.environ.get("MEETING_HINT_ASR_BACKEND"):
        cfg.asr.backend = os.environ["MEETING_HINT_ASR_BACKEND"]
    if os.environ.get("MEETING_HINT_ASR_MODEL_DIR"):
        cfg.asr.model_dir = os.environ["MEETING_HINT_ASR_MODEL_DIR"]
    if os.environ.get("MEETING_HINT_TEST_WAV"):
        cfg.audio.test_wav = os.environ["MEETING_HINT_TEST_WAV"]
    return cfg
