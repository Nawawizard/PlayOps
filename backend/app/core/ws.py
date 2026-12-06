"""WebSocket hub for real-time notifications.

Single-process hub: suitable for one API instance (the 30-50 user target).
To scale horizontally, replace `publish` with Postgres LISTEN/NOTIFY or Redis
pub/sub (see docs/DECISION_LOG.md, D-007)."""

import asyncio
import uuid
from collections import defaultdict
from typing import Any

from fastapi import WebSocket


class Hub:
    def __init__(self) -> None:
        self.connections: dict[uuid.UUID, set[WebSocket]] = defaultdict(set)
        self.loop: asyncio.AbstractEventLoop | None = None

    async def connect(self, user_id: uuid.UUID, ws: WebSocket) -> None:
        await ws.accept()
        self.loop = asyncio.get_running_loop()
        self.connections[user_id].add(ws)

    def disconnect(self, user_id: uuid.UUID, ws: WebSocket) -> None:
        self.connections[user_id].discard(ws)

    async def _send(self, user_id: uuid.UUID, message: dict[str, Any]) -> None:
        for ws in list(self.connections.get(user_id, ())):
            try:
                await ws.send_json(message)
            except Exception:  # noqa: BLE001 - dropped connection
                self.disconnect(user_id, ws)

    def publish(self, user_ids: list[uuid.UUID], message: dict[str, Any]) -> None:
        """Thread-safe: callable from sync endpoints running in the threadpool."""
        if self.loop is None or not self.loop.is_running():
            return
        for uid in user_ids:
            if self.connections.get(uid):
                asyncio.run_coroutine_threadsafe(self._send(uid, message), self.loop)


hub = Hub()
