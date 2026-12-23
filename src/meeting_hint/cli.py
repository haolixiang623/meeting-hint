"""CLI: start / pause / resume / stop style demo for Linux and file-based tests."""

from __future__ import annotations

import argparse
import logging
import threading
import time
from pathlib import Path

from .asr.factory import create_asr
from .asr.mock import DEFAULT_SCRIPT, MockAsr
from .audio.file_source import synthesize_silence_wav
from .config import load_config
from .pusher import Pusher
from .session import Session, run_file_session
from .state import InvalidTransition, State

log = logging.getLogger("meeting_hint")


def _zh(st: State) -> str:
    return {
        State.IDLE: "空闲",
        State.RECORDING: "录音中",
        State.PAUSED: "已暂停",
        State.STOPPED: "已停止",
    }[st]


def build_session(args: argparse.Namespace) -> Session:
    cfg = load_config(args.config)
    if getattr(args, 'webhook_url', ''):
        cfg.push.url = args.webhook_url
    if getattr(args, 'token', None) is not None:
        cfg.push.token = args.token
    if getattr(args, 'interval', None):
        cfg.push.interval_sec = float(args.interval)
    if getattr(args, 'asr', None):
        cfg.asr.backend = args.asr

    script = getattr(args, 'script', None)
    if (cfg.asr.backend or 'mock') == 'mock':
        asr = MockAsr(script_path=script) if script else MockAsr(script=DEFAULT_SCRIPT)
    else:
        asr = create_asr(cfg.asr, mock_script_path=script)

    pusher = None
    if not getattr(args, 'no_push', False):
        cfg.require_push()
        pusher = Pusher(url=cfg.push.url, token=cfg.push.token, target=cfg.push.target)

    return Session(
        asr=asr,
        pusher=pusher,
        interval_sec=cfg.push.interval_sec,
        on_text=lambda full, st: print(f'\n[{_zh(st)}] {full}', flush=True),
        on_push=lambda seg: print(
            f'\n>>> 已推送 seq={seg.seq} final={seg.is_final} text={seg.text!r}',
            flush=True,
        ),
    )


def cmd_demo(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    wav = args.audio or cfg.audio.test_wav
    if not wav:
        wav = str(Path("testdata") / "demo_silence.wav")
        synthesize_silence_wav(wav, duration_sec=args.duration)
        print(f"已生成测试静音音频: {wav}", flush=True)

    session = build_session(args)

    def feeder() -> None:
        try:
            run_file_session(
                session,
                wav,
                sample_rate=16000,
                realtime=args.realtime,
                chunk_ms=args.chunk_ms,
            )
        except Exception:
            log.exception("feeder failed")

    t = threading.Thread(target=feeder, daemon=True)
    t.start()

    if args.pause_at is not None:
        time.sleep(args.pause_at)
        if session.state == State.RECORDING:
            session.pause()
            print("\n--- 已暂停 ---", flush=True)
            time.sleep(args.pause_for)
            if session.state == State.PAUSED:
                session.resume()
                print("\n--- 已继续 ---", flush=True)

    t.join()
    print(f"\n完成: events={session.stats.events} pushes={session.stats.pushes}", flush=True)
    print(f"全文: {session.full_transcript()}", flush=True)
    if session.pusher:
        session.pusher.close()
    return 0


def cmd_interactive(args: argparse.Namespace) -> int:
    session = build_session(args)
    print("命令: start | pause | resume | stop | text <内容> | quit", flush=True)
    while True:
        try:
            line = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        if line in {"quit", "q", "exit"}:
            if session.state in (State.RECORDING, State.PAUSED):
                session.stop()
            break
        try:
            if line == "start":
                session.start()
                print("状态:", _zh(session.state))
            elif line == "pause":
                session.pause()
                print("状态:", _zh(session.state))
            elif line == "resume":
                session.resume()
                print("状态:", _zh(session.state))
            elif line == "stop":
                session.stop()
                print("状态:", _zh(session.state))
            elif line.startswith("text "):
                session.ingest_text(line[5:])
            else:
                print("未知命令")
        except InvalidTransition as e:
            print("无效操作:", e)
    if session.pusher:
        session.pusher.close()
    return 0


def _cmd_ui(args: argparse.Namespace) -> int:
    from .ui.tk_app import run_tk_app

    return run_tk_app(args)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="meeting-hint", description="会议本地转写推送工具")
    parser.add_argument("-c", "--config", default=None, help="config.toml 路径")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_demo = sub.add_parser("demo", help="用测试音频跑一遍（Linux 可测）")
    p_demo.add_argument("--audio", default="", help="wav 路径；省略则生成静音文件驱动 mock ASR")
    p_demo.add_argument("--duration", type=float, default=15.0)
    p_demo.add_argument("--webhook-url", default="")
    p_demo.add_argument("--token", default=None)
    p_demo.add_argument("--interval", type=float, default=None, help="推送间隔秒")
    p_demo.add_argument("--asr", default="mock")
    p_demo.add_argument("--script", default=None, help="mock ASR 脚本 JSON")
    p_demo.add_argument("--no-push", action="store_true")
    p_demo.add_argument("--realtime", action="store_true", help="按墙钟播放，便于手动暂停")
    p_demo.add_argument("--chunk-ms", type=int, default=200)
    p_demo.add_argument("--pause-at", type=float, default=None, help="开始后第几秒暂停")
    p_demo.add_argument("--pause-for", type=float, default=2.0)
    p_demo.set_defaults(func=cmd_demo)

    p_i = sub.add_parser("interactive", help="交互式 start/pause/stop")
    p_i.add_argument("--webhook-url", default="")
    p_i.add_argument("--token", default=None)
    p_i.add_argument("--interval", type=float, default=None)
    p_i.add_argument("--asr", default="mock")
    p_i.add_argument("--script", default=None)
    p_i.add_argument("--no-push", action="store_true")
    p_i.set_defaults(func=cmd_interactive)

    p_ui = sub.add_parser("ui", help="简易桌面窗口（Tk）")
    p_ui.add_argument("--webhook-url", default="")
    p_ui.add_argument("--token", default=None)
    p_ui.add_argument("--interval", type=float, default=3.0)
    p_ui.add_argument("--asr", default="mock")
    p_ui.add_argument("--no-push", action="store_true")
    p_ui.set_defaults(func=_cmd_ui)

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
