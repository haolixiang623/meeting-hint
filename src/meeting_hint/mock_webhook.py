"""Local test receiver: records POST bodies so we can assert order and pause/stop behavior."""

from __future__ import annotations

import argparse
import json
import logging
import signal
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

SHANGHAI = ZoneInfo('Asia/Shanghai')
log = logging.getLogger("mock_webhook")


class Store:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.items: list[dict[str, Any]] = []

    def add(self, item: dict[str, Any]) -> None:
        with self.lock:
            self.items.append(item)

    def snapshot(self) -> list[dict[str, Any]]:
        with self.lock:
            return list(self.items)


STORE = Store()
EXPECTED_TOKEN = ""
SAVE_PATH = ""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        log.info("%s - " + fmt, self.address_string(), *args)

    def do_GET(self) -> None:
        if self.path.startswith("/health"):
            self._json(200, {"ok": True, "count": len(STORE.snapshot())})
            return
        if self.path.startswith("/dump"):
            self._json(200, {"items": STORE.snapshot()})
            return
        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        if self.path.rstrip("/") != "/hook":
            self._json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        auth = self.headers.get("Authorization", "")
        if EXPECTED_TOKEN:
            want = f'Bearer {EXPECTED_TOKEN}'
            if auth != want:
                self._json(401, {"error": "unauthorized"})
                return
        try:
            body = json.loads(raw.decode('utf-8'))
        except json.JSONDecodeError:
            self._json(400, {"error": "invalid json"})
            return
        rec = {
            'received_at': datetime.now(tz=SHANGHAI).isoformat(timespec='seconds'),
            'authorization_present': bool(auth),
            'body': body,
        }
        STORE.add(rec)
        log.info(
            "got seq=%s final=%s state=%s text=%r",
            body.get("seq"),
            body.get("is_final"),
            body.get("state"),
            (body.get("text") or "")[:60],
        )
        self._json(200, {"ok": True, "seq": body.get("seq")})

    def _json(self, code: int, obj: dict[str, Any]) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def _save() -> None:
    if not SAVE_PATH:
        return
    Path(SAVE_PATH).write_text(
        json.dumps(STORE.snapshot(), ensure_ascii=False, indent=2),
        encoding='utf-8',
    )
    log.info("saved %s items to %s", len(STORE.snapshot()), SAVE_PATH)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="meeting-hint 本地 webhook 测试接收端")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--token", default="test-token", help="期望的 Bearer token")
    parser.add_argument("--save", default="", help="退出时把收到的 JSON 存到此路径")
    args = parser.parse_args(argv)

    global EXPECTED_TOKEN, SAVE_PATH
    EXPECTED_TOKEN = args.token
    SAVE_PATH = args.save

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server = ThreadingHTTPServer((args.host, args.port), Handler)

    def _shutdown(signum=None, frame=None):
        log.info("signal %s, shutting down", signum)
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    log.info("listening on http://%s:%s/hook  (GET /dump /health)", args.host, args.port)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        _save()
        log.info("bye, received=%s", len(STORE.snapshot()))


if __name__ == "__main__":
    main()
