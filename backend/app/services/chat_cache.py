from __future__ import annotations

import asyncio
import logging
from uuid import UUID

from app.core.config import settings
from app.services.cache_service import dumps_cache, loads_cache
from app.services.redis_service import get_redis

logger = logging.getLogger(__name__)

CHAT_CACHE_PREFIX = "buykaro:chat:v1:"


def conversations_user_key(user_id: UUID) -> str:
    return f"{CHAT_CACHE_PREFIX}conversations:user:{user_id}"


def messages_page_key(conversation_id: UUID, cursor: str | None) -> str:
    cursor_part = cursor or "start"
    return f"{CHAT_CACHE_PREFIX}messages:conv:{conversation_id}:cursor:{cursor_part}"


def conversation_key(conversation_id: UUID) -> str:
    return f"{CHAT_CACHE_PREFIX}conversation:{conversation_id}"


def unread_user_key(user_id: UUID) -> str:
    return f"{CHAT_CACHE_PREFIX}unread:user:{user_id}"


def undelivered_user_key(user_id: UUID) -> str:
    return f"{CHAT_CACHE_PREFIX}undelivered:user:{user_id}"


def online_user_key(user_id: UUID) -> str:
    return f"{CHAT_CACHE_PREFIX}online:user:{user_id}"


def pubsub_channel(conversation_id: UUID | str) -> str:
    return f"chat:conversation:{conversation_id}"


def user_pubsub_channel(user_id: UUID | str) -> str:
    return f"chat:user:{user_id}"


def ws_room(conversation_id: UUID | str) -> str:
    return pubsub_channel(conversation_id)


async def chat_cache_get(key: str) -> object | None:
    if not settings.CHAT_CACHE_ENABLED:
        return None
    try:
        redis_conn = await get_redis()
        raw = await redis_conn.get(key)
        if raw is None:
            return None
        return loads_cache(raw)
    except Exception:
        logger.warning("Chat cache get failed for %s", key, exc_info=True)
        return None


async def chat_cache_set(key: str, value: object, *, ttl_seconds: int) -> None:
    if not settings.CHAT_CACHE_ENABLED:
        return
    try:
        redis_conn = await get_redis()
        await redis_conn.setex(key, ttl_seconds, dumps_cache(value))
    except Exception:
        logger.warning("Chat cache set failed for %s", key, exc_info=True)


async def chat_cache_delete(*keys: str) -> None:
    if not settings.CHAT_CACHE_ENABLED or not keys:
        return
    try:
        redis_conn = await get_redis()
        await redis_conn.delete(*keys)
    except Exception:
        logger.warning("Chat cache delete failed for %s", keys, exc_info=True)


async def invalidate_conversation_messages(conversation_id: UUID) -> None:
    if not settings.CHAT_CACHE_ENABLED:
        return
    try:
        redis_conn = await get_redis()
        pattern = f"{CHAT_CACHE_PREFIX}messages:conv:{conversation_id}:*"
        keys: list[str] = []
        async for key in redis_conn.scan_iter(match=pattern, count=100):
            keys.append(key)
        if keys:
            await redis_conn.delete(*keys)
    except Exception:
        logger.warning(
            "Chat messages cache invalidation failed for %s",
            conversation_id,
            exc_info=True,
        )


async def invalidate_after_message(
    *,
    conversation_id: UUID,
    consumer_id: UUID,
    seller_user_id: UUID,
) -> None:
    await asyncio.gather(
        chat_cache_delete(
            conversations_user_key(consumer_id),
            conversations_user_key(seller_user_id),
            conversation_key(conversation_id),
            unread_user_key(consumer_id),
            unread_user_key(seller_user_id),
        ),
        invalidate_conversation_messages(conversation_id),
    )


async def invalidate_after_read(*, consumer_id: UUID, seller_user_id: UUID) -> None:
    await chat_cache_delete(
        conversations_user_key(consumer_id),
        conversations_user_key(seller_user_id),
        unread_user_key(consumer_id),
        unread_user_key(seller_user_id),
    )


async def invalidate_after_new_conversation(*, consumer_id: UUID, seller_user_id: UUID) -> None:
    await chat_cache_delete(
        conversations_user_key(consumer_id),
        conversations_user_key(seller_user_id),
    )


async def push_undelivered(user_id: UUID, payload: dict) -> None:
    try:
        redis_conn = await get_redis()
        await redis_conn.rpush(undelivered_user_key(user_id), dumps_cache(payload))
    except Exception:
        logger.warning("Failed to queue undelivered message for %s", user_id, exc_info=True)


async def flush_undelivered(user_id: UUID) -> list[dict]:
    try:
        redis_conn = await get_redis()
        key = undelivered_user_key(user_id)
        raw_items = await redis_conn.lrange(key, 0, -1)
        if raw_items:
            await redis_conn.delete(key)
        return [loads_cache(item) for item in raw_items]
    except Exception:
        logger.warning("Failed to flush undelivered messages for %s", user_id, exc_info=True)
        return []


async def set_user_online(user_id: UUID) -> None:
    try:
        redis_conn = await get_redis()
        await redis_conn.setex(online_user_key(user_id), settings.CHAT_ONLINE_TTL, "1")
    except Exception:
        logger.warning("Failed to set online status for %s", user_id, exc_info=True)


async def is_user_online(user_id: UUID) -> bool:
    try:
        redis_conn = await get_redis()
        return await redis_conn.exists(online_user_key(user_id)) > 0
    except Exception:
        return False
