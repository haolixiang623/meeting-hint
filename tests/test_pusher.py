import json
from http.server import BaseHTTPRequestHandler, HTTPServer
import threading

from meeting_hint.pusher import Pusher
from meeting_hint.segmenter import Segment


class _H(BaseHTTPRequestHandler):
    bodies = []

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n)
        auth = self.headers.get("Authorization")
        _H.bodies.append((auth, json.loads(raw.decode("utf-8"))))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"ok":true}')

    def log_message(self, *args):
        pass


def test_push_bearer_and_payload():
    _H.bodies.clear()
    server = HTTPServer(("127.0.0.1", 0), _H)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        p = Pusher(url=f"http://127.0.0.1:{port}/hook", token="secret", target="meeting-hint-bot")
        seg = Segment(seq=1, text="你好世界", emitted_at=0.0, is_final=False)
        payload = p.push(session_id="abc", segment=seg, state="recording")
        assert payload.seq == 1
        assert len(_H.bodies) == 1
        auth, body = _H.bodies[0]
        assert auth == "Bearer secret"
        assert body["text"] == "你好世界"
        assert body["session_id"] == "abc"
        assert body["target"] == "meeting-hint-bot"
        assert body["state"] == "recording"
        assert "+08:00" in body["ts"] or body["ts"].endswith("+08:00")
        p.close()
    finally:
        server.shutdown()
