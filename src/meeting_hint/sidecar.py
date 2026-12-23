"""JSON-lines sidecar for the macOS app.

stdin lines:
  {"cmd":"start"}
  {"cmd":"pause"}
  {"cmd":"resume"}
  {"cmd":"stop"}
  {"cmd":"pcm","sr":16000,"data":"<base64 s16le mono>"}

stdout lines:
  {"type":"transcript","text":"...","state":"recording"}
  {"type":"push","seq":1,"is_final":false}
  {"type":"error","message":"..."}
"""

from __future__ import annotations

import base64
import json
import logging
import sys

from .asr.factory import create_asr
from .config import load_config
from .pusher import Pusher
from .session import Session
from .state import InvalidTransition, State

log = logging.getLogger("meeting_hint.sidecar")


def emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    asr = create_asr(cfg.asr)
    pusher = None
    if cfg.push.url:
        pusher = Pusher(url=cfg.push.url, token=cfg.push.token, target=cfg.push.target)

    session = Session(
        asr=asr,
        pusher=pusher,
        interval_sec=cfg.push.interval_sec or 25.0,
        on_text=lambda full, st: emit({"type": "transcript", "text": full, "state": st.value}),
        on_push=lambda seg: emit(
            {"type": "push", "seq": seg.seq, "is_final": seg.is_final, "text": seg.text}
        ),
    )

    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            emit({"type": "error", "message": "invalid json"})
            continue
        cmd = msg.get("cmd")
        try:
            if cmd == "start":
                # New ASR instance each start so mock/stream state resets
                session.asr = create_asr(cfg.asr)
                session.start()
                emit({"type": "state", "state": session.state.value})
            elif cmd == "pause":
                session.pause()
                emit({"type": "state", "state": session.state.value})
            elif cmd == "resume":
                session.resume()
                emit({"type": "state", "state": session.state.value})
            elif cmd == "stop":
                session.stop()
                emit({"type": "state", "state": session.state.value})
            elif cmd == "pcm":
                data = base64.b64decode(msg.get("data") or "")
                sr = int(msg.get("sr") or 16000)
                session.feed_pcm(data, sample_rate=sr)
            else:
                emit({"type": "error", "message": f"unknown cmd {cmd}"})
        except InvalidTransition as e:
            emit({"type": "error", "message": str(e)})
        except Exception as e:  # noqa: BLE001
            log.exception("sidecar error")
            emit({"type": "error", "message": str(e)})

    if pusher:
        pusher.close()


if __name__ == "__main__":
    main()
