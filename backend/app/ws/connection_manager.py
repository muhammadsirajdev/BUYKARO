from __future__ import annotations

import asyncio
import logging
from collections import defaultdict

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect

from app.services.cache_service import dumps_cache

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self._rooms: dict[str, set[WebSocket]] = defaultdict(set)
        self._socket_rooms: dict[WebSocket, set[str]] = defaultdict(set)
        self._user_sockets: dict[str, set[WebSocket]] = defaultdict(set)
        self._socket_user: dict[WebSocket, str] = {}
        self._lock = asyncio.Lock()

    async def register_user(self, websocket: WebSocket, user_id: str) -> None:
        async with self._lock:
            self._user_sockets[user_id].add(websocket)
            self._socket_user[websocket] = user_id

    async def unregister_user(self, websocket: WebSocket) -> None:
        async with self._lock:
            user_id = self._socket_user.pop(websocket, None)
            if not user_id:
                return
            sockets = self._user_sockets.get(user_id)
            if not sockets:
                return
            sockets.discard(websocket)
            if not sockets:
                self._user_sockets.pop(user_id, None)

    async def connect(self, websocket: WebSocket, room: str) -> None:
        async with self._lock:
            self._rooms[room].add(websocket)
            self._socket_rooms[websocket].add(room)

    async def disconnect(self, websocket: WebSocket, room: str | None = None) -> None:
        async with self._lock:
            if room is None:
                rooms = list(self._socket_rooms.pop(websocket, set()))
            else:
                rooms = [room]
                self._socket_rooms[websocket].discard(room)

            for room_name in rooms:
                sockets = self._rooms.get(room_name)
                if not sockets:
                    continue
                sockets.discard(websocket)
                if not sockets:
                    self._rooms.pop(room_name, None)

    def room_member_count(self, room: str) -> int:
        return len(self._rooms.get(room, set()))

    def is_user_connected(self, user_id: str) -> bool:
        return bool(self._user_sockets.get(user_id))

    async def _send_payload(self, socket: WebSocket, payload: str, room: str | None = None) -> None:
        try:
            await socket.send_text(payload)
        except (WebSocketDisconnect, RuntimeError):
            await self.disconnect(socket, room)
        except Exception:
            logger.warning("WebSocket send failed", exc_info=True)
            await self.disconnect(socket, room)

    async def broadcast_to_room(self, room: str, message: dict) -> None:
        async with self._lock:
            sockets = list(self._rooms.get(room, set()))

        if not sockets:
            return

        payload = dumps_cache(message)
        await asyncio.gather(
            *[self._send_payload(socket, payload, room) for socket in sockets],
            return_exceptions=True,
        )

    async def send_to_user(self, user_id: str, message: dict) -> None:
        async with self._lock:
            sockets = list(self._user_sockets.get(user_id, set()))

        if not sockets:
            return

        payload = dumps_cache(message)
        await asyncio.gather(
            *[self._send_payload(socket, payload) for socket in sockets],
            return_exceptions=True,
        )


connection_manager = ConnectionManager()
