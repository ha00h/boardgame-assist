"""WebSocket 연결 관리 및 세션별 상태 브로드캐스트."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self._rooms: dict[int, set[WebSocket]] = defaultdict(set)

    async def connect(self, session_id: int, ws: WebSocket) -> None:
        await ws.accept()
        self._rooms[session_id].add(ws)

    def disconnect(self, session_id: int, ws: WebSocket) -> None:
        room = self._rooms.get(session_id)
        if room:
            room.discard(ws)
            if not room:
                self._rooms.pop(session_id, None)

    async def broadcast(self, session_id: int, payload: dict[str, Any]) -> None:
        room = list(self._rooms.get(session_id, ()))
        dead: list[WebSocket] = []
        for ws in room:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(session_id, ws)

    def connection_count(self, session_id: int) -> int:
        return len(self._rooms.get(session_id, ()))
