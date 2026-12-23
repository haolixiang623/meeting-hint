"""End-to-end on Linux: file audio + mock ASR + local webhook + pause/stop behavior."""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from meeting_hint.asr.mock import MockAsr
from meeting_hint.audio.file_source import synthesize_silence_wav
from meeting_hint.pusher import Pusher
from meeting_hint.session import Session
from meeting_hint.state import State


class _Recv(BaseHTTPRequestHandler):
    items: list[dict] = []
    token = "test-token"

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n)
        auth = self.headers.get("Authorization", "")
        if auth != f"Bearer {_Recv.token}":
            self.send_response(401)
            self.end_headers()
            return
        body = json.loads(raw.decode("utf-8"))
        _Recv.items.append(body)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"ok":true}')

    def log_message(self, *a):
        pass


def _start_server():
    _Recv.items = []
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Recv)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd


def test_push_order_and_final_on_stop(tmp_path: Path):
    httpd = _start_server()
    port = httpd.server_address[1]
    wav = tmp_path / "t.wav"
    synthesize_silence_wav(wav, duration_sec=6.0)

    script = [
        {"t": 0.2, "text": "第一句。"},
        {"t": 1.0, "text": "第二句。"},
        {"t": 2.0, "text": "第三句。"},
        {"t": 4.0, "text": "第四句。"},
    ]
    pusher = Pusher(url=f"http://127.0.0.1:{port}/hook", token="test-token")
    session = Session(asr=MockAsr(script=script), pusher=pusher, interval_sec=1.5)

    from meeting_hint.audio.file_source import iter_wav_pcm

    session.start()
    assert session.state == State.RECORDING
    for i, chunk in enumerate(iter_wav_pcm(wav, chunk_ms=100)):
        session.feed_pcm(chunk)
        # mid-way pause: should not push while paused, and should not ingest
        if i == 15:  # ~1.5s
            session.pause()
            assert session.state == State.PAUSED
            time.sleep(0.2)
            before = list(_Recv.items)
            # feed while paused — ignored
            session.feed_pcm(chunk)
            time.sleep(0.1)
            assert _Recv.items == before
            session.resume()
            assert session.state == State.RECORDING
    session.stop()
    assert session.state == State.STOPPED
    pusher.close()
    httpd.shutdown()

    assert _Recv.items, "应至少收到一次推送"
    seqs = [x["seq"] for x in _Recv.items]
    assert seqs == sorted(seqs)
    assert seqs == list(range(1, len(seqs) + 1))
    # last push should be final from stop
    assert _Recv.items[-1]["is_final"] is True
    assert _Recv.items[-1]["state"] == "stopped"
    full = "".join(x["text"] for x in _Recv.items)
    assert "第一句" in full
    # 暂停期间不应丢已缓冲内容；恢复后继续
    assert session.full_transcript()


def test_no_push_while_paused_until_resume_flush(tmp_path: Path):
    httpd = _start_server()
    port = httpd.server_address[1]
    pusher = Pusher(url=f"http://127.0.0.1:{port}/hook", token="test-token")
    session = Session(
        asr=MockAsr(script=[{"t": 0, "text": "仅一句"}]),
        pusher=pusher,
        interval_sec=10.0,  # large; we flush via stop
    )
    session.start()
    session.ingest_text("暂停前")
    session.pause()
    session.ingest_text("暂停中应忽略")
    assert "暂停中应忽略" not in session.full_transcript()
    session.resume()
    session.ingest_text("恢复后")
    session.stop()
    pusher.close()
    httpd.shutdown()

    texts = [x["text"] for x in _Recv.items]
    assert len(texts) == 1
    assert "暂停前" in texts[0]
    assert "恢复后" in texts[0]
    assert "暂停中应忽略" not in texts[0]
    assert _Recv.items[0]["is_final"] is True
