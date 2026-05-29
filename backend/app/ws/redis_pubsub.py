from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Any, Callable, Coroutine

from app.services.cache_service import dumps_cache, loads_cache
from app.services.chat_cache import pubsub_channel, user_pubsub_channel, ws_room
from app.services.redis_service import get_redis
from app.ws.connection_manager import connection_manager

logger = logging.getLogger(__name__)

# redis-py requires at least one subscription before get_message() works.
_KEEPALIVE_CHANNEL = "chat:__broker_keepalive__"
_USER_CHANNEL_PREFIX = "chat:user:"

BroadcastHandler = Callable[[str, dict[str, Any]], Coroutine[Any, Any, None]]


class ChatPubSubBroker:
    """Redis pub/sub bridge for cross-instance chat delivery."""

    def __init__(self) -> None:
        self._listener_task: asyncio.Task | None = None
        self._pubsub = None
        self._channel_refs: dict[str, int] = defaultdict(int)
        self._lock = asyncio.Lock()
        self._ready = asyncio.Event()

    async def start(self) -> None:
        redis_conn = await get_redis()
        self._pubsub = redis_conn.pubsub()
        await self._pubsub.subscribe(_KEEPALIVE_CHANNEL)
        self._listener_task = asyncio.create_task(self._listen_loop())
        self._ready.set()

    async def stop(self) -> None:
        self._ready.clear()
        if self._listener_task:
            self._listener_task.cancel()
            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass
            self._listener_task = None
        if self._pubsub is not None:
            try:
                await self._pubsub.unsubscribe(_KEEPALIVE_CHANNEL)
            except Exception:
                pass
            await self._pubsub.aclose()
            self._pubsub = None
        self._channel_refs.clear()

    async def publish(self, conversation_id: str, message: dict[str, Any]) -> None:
        """Legacy entry point — prefer deliver_chat_event in ws/delivery.py."""
        room = ws_room(conversation_id)
        await connection_manager.broadcast_to_room(room, message)
        try:
            redis_conn = await get_redis()
            await redis_conn.publish(room, dumps_cache(message))
        except Exception:
            logger.warning("Redis publish failed; local delivery already sent", exc_info=True)

    async def publish_to_user(self, user_id: str, message: dict[str, Any]) -> None:
        channel = user_pubsub_channel(user_id)
        try:
            redis_conn = await get_redis()
            await redis_conn.publish(channel, dumps_cache(message))
        except Exception:
            logger.warning("Redis user publish failed for %s", user_id, exc_info=True)

    async def subscribe_conversation(self, conversation_id: str) -> None:
        await self._ready.wait()
        channel = pubsub_channel(conversation_id)
        async with self._lock:
            self._channel_refs[channel] += 1
            if self._channel_refs[channel] == 1 and self._pubsub is not None:
                await self._pubsub.subscribe(channel)

    async def unsubscribe_conversation(self, conversation_id: str) -> None:
        channel = pubsub_channel(conversation_id)
        async with self._lock:
            if channel not in self._channel_refs:
                return
            self._channel_refs[channel] -= 1
            if self._channel_refs[channel] <= 0:
                del self._channel_refs[channel]
                if self._pubsub is not None:
                    await self._pubsub.unsubscribe(channel)

    async def subscribe_user(self, user_id: str) -> None:
        await self._ready.wait()
        channel = user_pubsub_channel(user_id)
        async with self._lock:
            self._channel_refs[channel] += 1
            if self._channel_refs[channel] == 1 and self._pubsub is not None:
                await self._pubsub.subscribe(channel)

    async def unsubscribe_user(self, user_id: str) -> None:
        channel = user_pubsub_channel(user_id)
        async with self._lock:
            if channel not in self._channel_refs:
                return
            self._channel_refs[channel] -= 1
            if self._channel_refs[channel] <= 0:
                del self._channel_refs[channel]
                if self._pubsub is not None:
                    await self._pubsub.unsubscribe(channel)

    async def _listen_loop(self) -> None:
        assert self._pubsub is not None
        while True:
            try:
                message = await self._pubsub.get_message(
                    ignore_subscribe_messages=True,
                    timeout=1.0,
                )
                if not message or message.get("type") != "message":
                    continue
                channel = message.get("channel")
                data = message.get("data")
                if not channel or not data or channel == _KEEPALIVE_CHANNEL:
                    continue
                payload = loads_cache(data) if isinstance(data, str) else data
                if not isinstance(payload, dict):
                    continue
                if channel.startswith(_USER_CHANNEL_PREFIX):
                    user_id = channel[len(_USER_CHANNEL_PREFIX) :]
                    await connection_manager.send_to_user(user_id, payload)
                else:
                    await connection_manager.broadcast_to_room(channel, payload)
            except asyncio.CancelledError:
                raise
            except RuntimeError as exc:
                if "pubsub connection not set" in str(exc):
                    await asyncio.sleep(0.5)
                    continue
                logger.warning("Pub/sub listener error", exc_info=True)
                await asyncio.sleep(0.5)
            except Exception:
                logger.warning("Pub/sub listener error", exc_info=True)
                await asyncio.sleep(0.5)


chat_pubsub = ChatPubSubBroker()
