import hashlib
import time

import redis.asyncio as redis

from app.core.config import settings

redis_client: redis.Redis | None = None


async def get_redis() -> redis.Redis:
    global redis_client
    if redis_client is None:
        redis_client = redis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
        )
    return redis_client


async def close_redis() -> None:
    global redis_client
    if redis_client is not None:
        await redis_client.aclose()
        redis_client = None


def get_access_token_blacklist_key(token: str) -> str:
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    return f"blacklist:access:{token_hash}"


async def blacklist_access_token(token: str, expires_at_timestamp: int) -> None:
    ttl_seconds = expires_at_timestamp - int(time.time())
    if ttl_seconds <= 0:
        return

    redis_conn = await get_redis()
    await redis_conn.setex(get_access_token_blacklist_key(token), ttl_seconds, "1")


async def is_access_token_blacklisted(token: str) -> bool:
    redis_conn = await get_redis()
    return await redis_conn.exists(get_access_token_blacklist_key(token)) > 0
