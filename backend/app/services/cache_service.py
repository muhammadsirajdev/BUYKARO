from __future__ import annotations

import json
import logging
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any
from uuid import UUID

from app.core.config import settings
from app.services.redis_service import get_redis

logger = logging.getLogger(__name__)

ADMIN_CACHE_PREFIX = "buykaro:admin:v1:"
CONSUMER_CACHE_PREFIX = "buykaro:consumer:v1:"


def admin_analytics_key() -> str:
    return f"{ADMIN_CACHE_PREFIX}analytics:summary"


def admin_categories_key() -> str:
    return f"{ADMIN_CACHE_PREFIX}categories:list"


def admin_products_moderation_key() -> str:
    return f"{ADMIN_CACHE_PREFIX}products:moderation"


def admin_sellers_key(status: str | None) -> str:
    suffix = status if status else "all"
    return f"{ADMIN_CACHE_PREFIX}sellers:list:{suffix}"


def all_admin_sellers_keys() -> list[str]:
    return [
        admin_sellers_key(None),
        admin_sellers_key("pending"),
        admin_sellers_key("approved"),
        admin_sellers_key("rejected"),
    ]


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return {"__decimal__": str(value)}
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return {"__datetime__": value.isoformat()}
    if isinstance(value, date):
        return {"__date__": value.isoformat()}
    if isinstance(value, Enum):
        return value.value
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _json_object_hook(item: dict[str, Any]) -> Any:
    if set(item.keys()) == {"__decimal__"}:
        return Decimal(item["__decimal__"])
    if set(item.keys()) == {"__datetime__"}:
        return datetime.fromisoformat(item["__datetime__"])
    if set(item.keys()) == {"__date__"}:
        return date.fromisoformat(item["__date__"])
    return item


def dumps_cache(value: Any) -> str:
    return json.dumps(value, default=_json_default)


def loads_cache(raw: str) -> Any:
    return json.loads(raw, object_hook=_json_object_hook)


async def cache_get(key: str) -> Any | None:
    if not settings.ADMIN_CACHE_ENABLED:
        return None
    try:
        redis_conn = await get_redis()
        raw = await redis_conn.get(key)
        if raw is None:
            return None
        return loads_cache(raw)
    except Exception:
        logger.warning("Cache get failed for key %s", key, exc_info=True)
        return None


async def cache_set(key: str, value: Any, *, ttl_seconds: int) -> None:
    if not settings.ADMIN_CACHE_ENABLED:
        return
    try:
        redis_conn = await get_redis()
        await redis_conn.setex(key, ttl_seconds, dumps_cache(value))
    except Exception:
        logger.warning("Cache set failed for key %s", key, exc_info=True)


async def cache_delete(*keys: str) -> None:
    if not settings.ADMIN_CACHE_ENABLED or not keys:
        return
    try:
        redis_conn = await get_redis()
        await redis_conn.delete(*keys)
    except Exception:
        logger.warning("Cache delete failed for keys %s", keys, exc_info=True)


async def invalidate_admin_analytics() -> None:
    await cache_delete(admin_analytics_key())


async def invalidate_admin_categories() -> None:
    await cache_delete(admin_categories_key())


async def invalidate_admin_products() -> None:
    await cache_delete(admin_products_moderation_key())


async def invalidate_admin_sellers() -> None:
    await cache_delete(*all_admin_sellers_keys())


async def invalidate_admin_seller_writes() -> None:
    await invalidate_admin_sellers()
    await invalidate_admin_analytics()


async def invalidate_admin_product_writes() -> None:
    await invalidate_admin_products()
    await invalidate_admin_analytics()


# ---------------------------------------------------------------------------
# Consumer cache keys
# ---------------------------------------------------------------------------

def consumer_products_key(
    search: str | None,
    category_id: UUID | None,
    seller_id: UUID | None,
    sort_by: str,
    sort_order: str,
    limit: int,
    offset: int,
    randomize: bool,
) -> str:
    parts = f"{search}:{category_id}:{seller_id}:{sort_by}:{sort_order}:{limit}:{offset}:{randomize}"
    return f"{CONSUMER_CACHE_PREFIX}products:{parts}"


def consumer_product_detail_key(product_id: UUID) -> str:
    return f"{CONSUMER_CACHE_PREFIX}product:{product_id}"


def consumer_categories_key() -> str:
    return f"{CONSUMER_CACHE_PREFIX}categories"


def consumer_cart_key(consumer_id: UUID) -> str:
    return f"{CONSUMER_CACHE_PREFIX}cart:{consumer_id}"


def consumer_orders_key(consumer_id: UUID, limit: int, offset: int) -> str:
    return f"{CONSUMER_CACHE_PREFIX}orders:{consumer_id}:{limit}:{offset}"


def consumer_order_detail_key(consumer_id: UUID, order_id: UUID) -> str:
    return f"{CONSUMER_CACHE_PREFIX}order:{consumer_id}:{order_id}"


def auth_session_key(token_hash: str) -> str:
    return f"{CONSUMER_CACHE_PREFIX}auth_session:{token_hash}"


# ---------------------------------------------------------------------------
# Consumer cache get / set (respects CONSUMER_CACHE_ENABLED)
# ---------------------------------------------------------------------------

async def consumer_cache_get(key: str) -> Any | None:
    if not settings.CONSUMER_CACHE_ENABLED:
        return None
    try:
        redis_conn = await get_redis()
        raw = await redis_conn.get(key)
        if raw is None:
            return None
        return loads_cache(raw)
    except Exception:
        logger.warning("Consumer cache get failed for key %s", key, exc_info=True)
        return None


async def consumer_cache_set(key: str, value: Any, *, ttl_seconds: int) -> None:
    if not settings.CONSUMER_CACHE_ENABLED:
        return
    try:
        redis_conn = await get_redis()
        await redis_conn.setex(key, ttl_seconds, dumps_cache(value))
    except Exception:
        logger.warning("Consumer cache set failed for key %s", key, exc_info=True)


async def consumer_cache_delete(*keys: str) -> None:
    if not settings.CONSUMER_CACHE_ENABLED or not keys:
        return
    try:
        redis_conn = await get_redis()
        await redis_conn.delete(*keys)
    except Exception:
        logger.warning("Consumer cache delete failed for keys %s", keys, exc_info=True)


async def invalidate_consumer_cart(consumer_id: UUID) -> None:
    await consumer_cache_delete(consumer_cart_key(consumer_id))


async def invalidate_consumer_orders(consumer_id: UUID) -> None:
    """Delete all cached order pages for a consumer via pattern scan."""
    if not settings.CONSUMER_CACHE_ENABLED:
        return
    try:
        redis_conn = await get_redis()
        pattern = f"{CONSUMER_CACHE_PREFIX}orders:{consumer_id}:*"
        keys: list[str] = []
        async for key in redis_conn.scan_iter(match=pattern, count=100):
            keys.append(key)
        if keys:
            await redis_conn.delete(*keys)
    except Exception:
        logger.warning("Consumer orders cache invalidation failed for %s", consumer_id, exc_info=True)


async def invalidate_consumer_products() -> None:
    """Delete all cached product listings via pattern scan."""
    if not settings.CONSUMER_CACHE_ENABLED:
        return
    try:
        redis_conn = await get_redis()
        pattern = f"{CONSUMER_CACHE_PREFIX}products:*"
        keys: list[str] = []
        async for key in redis_conn.scan_iter(match=pattern, count=200):
            keys.append(key)
        if keys:
            await redis_conn.delete(*keys)
    except Exception:
        logger.warning("Consumer products cache invalidation failed", exc_info=True)


# ---------------------------------------------------------------------------
# Seller cache keys
# ---------------------------------------------------------------------------

SELLER_CACHE_PREFIX = "buykaro:seller:v1:"


def seller_dashboard_key(seller_profile_id: UUID) -> str:
    return f"{SELLER_CACHE_PREFIX}dashboard:{seller_profile_id}"


def seller_low_stock_key(seller_profile_id: UUID) -> str:
    return f"{SELLER_CACHE_PREFIX}lowstock:{seller_profile_id}"


def seller_products_key(seller_profile_id: UUID, limit: int, offset: int) -> str:
    return f"{SELLER_CACHE_PREFIX}products:{seller_profile_id}:{limit}:{offset}"


def seller_orders_key(seller_profile_id: UUID, limit: int, offset: int, days: int) -> str:
    return f"{SELLER_CACHE_PREFIX}orders:{seller_profile_id}:{days}:{limit}:{offset}"


def seller_order_detail_key(seller_profile_id: UUID, order_id: UUID) -> str:
    return f"{SELLER_CACHE_PREFIX}order:{seller_profile_id}:{order_id}"


def seller_product_detail_key(seller_profile_id: UUID, product_id: UUID) -> str:
    return f"{SELLER_CACHE_PREFIX}product:{seller_profile_id}:{product_id}"


def seller_categories_key() -> str:
    return f"{SELLER_CACHE_PREFIX}categories"


def seller_profile_key(user_id: UUID) -> str:
    return f"{SELLER_CACHE_PREFIX}profile:{user_id}"


def seller_bootstrap_key(seller_profile_id: UUID) -> str:
    return f"{SELLER_CACHE_PREFIX}bootstrap:{seller_profile_id}"


async def seller_cache_get(key: str) -> Any | None:
    if not settings.SELLER_CACHE_ENABLED:
        return None
    try:
        redis_conn = await get_redis()
        raw = await redis_conn.get(key)
        if raw is None:
            return None
        return loads_cache(raw)
    except Exception:
        logger.warning("Seller cache get failed for key %s", key, exc_info=True)
        return None


async def seller_cache_set(key: str, value: Any, *, ttl_seconds: int) -> None:
    if not settings.SELLER_CACHE_ENABLED:
        return
    try:
        redis_conn = await get_redis()
        await redis_conn.setex(key, ttl_seconds, dumps_cache(value))
    except Exception:
        logger.warning("Seller cache set failed for key %s", key, exc_info=True)


async def seller_cache_delete(*keys: str) -> None:
    if not settings.SELLER_CACHE_ENABLED or not keys:
        return
    try:
        redis_conn = await get_redis()
        await redis_conn.delete(*keys)
    except Exception:
        logger.warning("Seller cache delete failed for keys %s", keys, exc_info=True)


async def _invalidate_seller_pattern(pattern: str) -> None:
    if not settings.SELLER_CACHE_ENABLED:
        return
    try:
        redis_conn = await get_redis()
        keys: list[str] = []
        async for key in redis_conn.scan_iter(match=pattern, count=100):
            keys.append(key)
        if keys:
            await redis_conn.delete(*keys)
    except Exception:
        logger.warning("Seller cache pattern invalidation failed for %s", pattern, exc_info=True)


async def invalidate_seller_dashboard(seller_profile_id: UUID) -> None:
    await seller_cache_delete(
        seller_dashboard_key(seller_profile_id),
        seller_low_stock_key(seller_profile_id),
        seller_bootstrap_key(seller_profile_id),
    )


async def invalidate_seller_products(seller_profile_id: UUID) -> None:
    await _invalidate_seller_pattern(f"{SELLER_CACHE_PREFIX}products:{seller_profile_id}:*")
    await _invalidate_seller_pattern(f"{SELLER_CACHE_PREFIX}product:{seller_profile_id}:*")


async def invalidate_seller_orders(seller_profile_id: UUID) -> None:
    await _invalidate_seller_pattern(f"{SELLER_CACHE_PREFIX}orders:{seller_profile_id}:*")


async def invalidate_seller_order_detail(seller_profile_id: UUID, order_id: UUID) -> None:
    await seller_cache_delete(seller_order_detail_key(seller_profile_id, order_id))


async def invalidate_seller_product_writes(seller_profile_id: UUID) -> None:
    await invalidate_seller_dashboard(seller_profile_id)
    await invalidate_seller_products(seller_profile_id)


async def invalidate_seller_order_writes(seller_profile_id: UUID, order_id: UUID | None = None) -> None:
    await invalidate_seller_dashboard(seller_profile_id)
    await invalidate_seller_orders(seller_profile_id)
    if order_id is not None:
        await invalidate_seller_order_detail(seller_profile_id, order_id)
