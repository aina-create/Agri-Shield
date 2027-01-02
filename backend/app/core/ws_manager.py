"""In-memory WebSocket connection manager scoped per authenticated user."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

from fastapi import WebSocket


class AlertConnectionManager:
    """Tracks live WebSocket connections grouped by farm owner user ID."""

    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, user_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[user_id].add(websocket)

    async def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        async with self._lock:
            sockets = self._connections.get(user_id)
            if sockets is None:
                return
            sockets.discard(websocket)
            if not sockets:
                self._connections.pop(user_id, None)

    async def send_to_user(self, user_id: int, message: dict[str, Any]) -> None:
        """Broadcast JSON payload to all active sockets belonging to `user_id`."""
        async with self._lock:
            sockets = list(self._connections.get(user_id, ()))

        stale: list[WebSocket] = []
        for ws in sockets:
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)

        if stale:
            async with self._lock:
                user_sockets = self._connections.get(user_id)
                if user_sockets is not None:
                    for ws in stale:
                        user_sockets.discard(ws)
                    if not user_sockets:
                        self._connections.pop(user_id, None)

    def active_count(self, user_id: int | None = None) -> int:
        if user_id is not None:
            return len(self._connections.get(user_id, ()))
        return sum(len(sockets) for sockets in self._connections.values())


alert_ws_manager = AlertConnectionManager()
