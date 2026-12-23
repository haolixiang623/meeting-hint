"""HTTP POST newly transcribed text to a configurable webhook."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from .segmenter import Segment

log = logging.getLogger(__name__)
SHANGHAI = ZoneInfo("Asia/Shanghai")


@dataclass
class PushPayload:
    session_id: str
    seq: int
    text: str
    is_final: bool
    state: str
    target: str
    ts: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class Pusher:
    def __init__(
        self,
        url: str,
        token: str = "",
        target: str = "meeting-hint-bot",
        timeout: float = 30.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.url = url
        self.token = token
        self.target = target
        self.timeout = timeout
        self._client = client
        self._owns_client = client is None
        self.sent: list[PushPayload] = []

    def _get_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=self.timeout)
        return self._client

    def close(self) -> None:
        if self._owns_client and self._client is not None:
            self._client.close()
            self._client = None

    def build_payload(
        self,
        *,
        session_id: str,
        segment: Segment,
        state: str,
    ) -> PushPayload:
        now = datetime.now(tz=SHANGHAI)
        return PushPayload(
            session_id=session_id,
            seq=segment.seq,
            text=segment.text,
            is_final=segment.is_final,
            state=state,
            target=self.target,
            ts=now.isoformat(timespec="seconds"),
        )

    def push(
        self,
        *,
        session_id: str,
        segment: Segment,
        state: str,
    ) -> PushPayload:
        payload = self.build_payload(session_id=session_id, segment=segment, state=state)
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        body = json.dumps(payload.to_dict(), ensure_ascii=False)
        log.info("push seq=%s final=%s bytes=%s", payload.seq, payload.is_final, len(body))
        resp = self._get_client().post(self.url, content=body.encode("utf-8"), headers=headers)
        resp.raise_for_status()
        self.sent.append(payload)
        return payload
