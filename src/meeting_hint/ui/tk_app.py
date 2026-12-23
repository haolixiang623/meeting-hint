"""简易 Tk 界面：开始 / 暂停 / 继续 / 停止 + 实时文字 + 状态。

在 Linux 上用于联调状态机与推送；macOS 正式体验见 macos/MeetingHint。
"""

from __future__ import annotations

import argparse
import threading
import tkinter as tk
from tkinter import scrolledtext, messagebox
from pathlib import Path

from ..asr.mock import DEFAULT_SCRIPT, MockAsr
from ..audio.file_source import synthesize_silence_wav, iter_wav_pcm
from ..config import load_config
from ..pusher import Pusher
from ..session import Session
from ..state import InvalidTransition, State


def run_tk_app(args: argparse.Namespace) -> int:
    cfg = load_config(getattr(args, "config", None))
    if getattr(args, "webhook_url", ""):
        cfg.push.url = args.webhook_url
    if getattr(args, "token", None) is not None:
        cfg.push.token = args.token
    interval = getattr(args, "interval", None) or cfg.push.interval_sec or 3.0

    root = tk.Tk()
    root.title("会议提示 · meeting-hint")
    root.geometry("640x420")

    status_var = tk.StringVar(value="状态：空闲")
    tk.Label(root, textvariable=status_var, font=("PingFang SC", 14)).pack(anchor="w", padx=12, pady=8)

    text = scrolledtext.ScrolledText(root, wrap=tk.WORD, height=16)
    text.pack(fill=tk.BOTH, expand=True, padx=12, pady=4)

    session_box: dict[str, Session | None] = {"s": None}
    feeder_stop = threading.Event()

    def set_status(st: State) -> None:
        mapping = {
            State.IDLE: "空闲",
            State.RECORDING: "录音中",
            State.PAUSED: "已暂停",
            State.STOPPED: "已停止",
        }
        status_var.set(f"状态：{mapping[st]}")

    def ensure_session() -> Session:
        if session_box["s"] is None or session_box["s"].state == State.STOPPED:
            pusher = None
            if not getattr(args, "no_push", False):
                try:
                    cfg.require_push()
                except ValueError as e:
                    messagebox.showerror("配置", str(e))
                    raise
                pusher = Pusher(url=cfg.push.url, token=cfg.push.token, target=cfg.push.target)

            def on_text(full: str, st: State) -> None:
                root.after(0, lambda: _update_text(full, st))

            def on_push(seg) -> None:
                root.after(
                    0,
                    lambda: text.insert(
                        tk.END, f"\n>>> 推送 seq={seg.seq} final={seg.is_final}\n"
                    ),
                )

            session_box["s"] = Session(
                asr=MockAsr(script=DEFAULT_SCRIPT),
                pusher=pusher,
                interval_sec=float(interval),
                on_text=on_text,
                on_push=on_push,
            )
        return session_box["s"]  # type: ignore

    def _update_text(full: str, st: State) -> None:
        text.delete("1.0", tk.END)
        text.insert(tk.END, full)
        set_status(st)

    def start_feeder(sess: Session) -> None:
        feeder_stop.clear()
        wav = Path("testdata") / "ui_silence.wav"
        synthesize_silence_wav(wav, duration_sec=20)

        def run() -> None:
            for chunk in iter_wav_pcm(wav, chunk_ms=200):
                if feeder_stop.is_set() or sess.state == State.STOPPED:
                    break
                sess.feed_pcm(chunk, sample_rate=16000)
                feeder_stop.wait(0.05)
            if sess.state == State.RECORDING:
                # keep idle until user stops; don't auto-stop when wav ends in UI demo
                pass

        threading.Thread(target=run, daemon=True).start()

    def on_start() -> None:
        try:
            sess = ensure_session()
            if sess.state == State.STOPPED:
                # rebuild
                session_box["s"] = None
                sess = ensure_session()
            sess.start()
            set_status(sess.state)
            start_feeder(sess)
        except (InvalidTransition, ValueError) as e:
            messagebox.showerror("无法开始", str(e))

    def on_pause() -> None:
        try:
            sess = session_box["s"]
            if not sess:
                return
            sess.pause()
            set_status(sess.state)
        except InvalidTransition as e:
            messagebox.showerror("无法暂停", str(e))

    def on_resume() -> None:
        try:
            sess = session_box["s"]
            if not sess:
                return
            sess.resume()
            set_status(sess.state)
        except InvalidTransition as e:
            messagebox.showerror("无法继续", str(e))

    def on_stop() -> None:
        try:
            feeder_stop.set()
            sess = session_box["s"]
            if not sess:
                return
            if sess.state in (State.RECORDING, State.PAUSED):
                sess.stop()
            set_status(sess.state)
        except InvalidTransition as e:
            messagebox.showerror("无法停止", str(e))

    bar = tk.Frame(root)
    bar.pack(fill=tk.X, padx=12, pady=8)
    tk.Button(bar, text="开始", command=on_start, width=8).pack(side=tk.LEFT, padx=4)
    tk.Button(bar, text="暂停", command=on_pause, width=8).pack(side=tk.LEFT, padx=4)
    tk.Button(bar, text="继续", command=on_resume, width=8).pack(side=tk.LEFT, padx=4)
    tk.Button(bar, text="停止", command=on_stop, width=8).pack(side=tk.LEFT, padx=4)

    hint = (
        "说明：此窗口在 Linux 上用静音 wav + mock 转写演示按钮与推送。"
        "真正的系统声音/麦克风采集只在 macOS App 中实现。"
    )
    tk.Label(root, text=hint, wraplength=600, justify=tk.LEFT, fg="#555").pack(
        anchor="w", padx=12, pady=4
    )

    root.mainloop()
    return 0
