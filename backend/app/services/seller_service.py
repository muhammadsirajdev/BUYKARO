from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.config import settings
from app.models.catalog import Categories, Products
from app.models.order import OrderItems, Orders, OrderStatus, PaymentStatus
from app.models.store import SellerProfiles
from app.services.cache_service import (
    seller_bootstrap_key,
    seller_cache_get,
    seller_cache_set,
    seller_categories_key,
    seller_dashboard_key,
    seller_low_stock_key,
    seller_product_detail_key,
    seller_products_key,
    seller_profile_key,
)
from app.services.catalog_service import (
    get_seller_profile_for_user,
    seller_product_load_options,
    serialize_category,
    serialize_product,
)
from app.services.order_service import serialize_seller_order

DEFAULT_PRODUCTS_LIMIT = 20


def _seller_order_load_query(seller_profile_id: UUID):
    return select(Orders).options(
        joinedload(Orders.consumer),
        joinedload(Orders.delivery_address),
        selectinload(Orders.items.and_(OrderItems.seller_profile_id == seller_profile_id)),
    )


async def resolve_seller_profile_id(db: AsyncSession, user_id: UUID) -> UUID:
    cache_key = seller_profile_key(user_id)
    cached = await seller_cache_get(cache_key)
    if cached is not None:
        return UUID(str(cached))

    profile = await get_seller_profile_for_user(db, user_id)
    profile_id = getattr(profile, "id")
    await seller_cache_set(cache_key, str(profile_id), ttl_seconds=settings.SELLER_CACHE_PROFILE_TTL)
    return profile_id


async def _fetch_dashboard_stats(db: AsyncSession, seller_profile_id: UUID) -> dict[str, Any]:
    """Product + order aggregates in a single database round trip."""
    product_filters = (
        Products.seller_profile_id == seller_profile_id,
        Products.is_deleted.is_(False),
    )
    row = (
        await db.execute(
            select(
                select(func.count(Products.id)).where(*product_filters).scalar_subquery().label("total_products"),
                select(func.count(Products.id))
                .where(*product_filters, Products.is_active.is_(True))
                .scalar_subquery()
                .label("active_products"),
                select(func.count(OrderItems.id))
                .where(
                    OrderItems.seller_profile_id == seller_profile_id,
                    OrderItems.status == OrderStatus.to_be_shipped,
                    Orders.payment_status == PaymentStatus.paid,
                )
                .join(Orders, Orders.id == OrderItems.order_id)
                .scalar_subquery()
                .label("to_be_shipped"),
                select(func.count(OrderItems.id))
                .where(
                    OrderItems.seller_profile_id == seller_profile_id,
                    OrderItems.status == OrderStatus.shipped,
                    Orders.payment_status == PaymentStatus.paid,
                )
                .join(Orders, Orders.id == OrderItems.order_id)
                .scalar_subquery()
                .label("shipped"),
                select(func.count(OrderItems.id))
                .where(
                    OrderItems.seller_profile_id == seller_profile_id,
                    OrderItems.status == OrderStatus.delivered,
                    Orders.payment_status == PaymentStatus.paid,
                )
                .join(Orders, Orders.id == OrderItems.order_id)
                .scalar_subquery()
                .label("delivered"),
                select(func.coalesce(func.sum(OrderItems.total_price), 0))
                .where(
                    OrderItems.seller_profile_id == seller_profile_id,
                    Orders.payment_status == PaymentStatus.paid,
                )
                .join(Orders, Orders.id == OrderItems.order_id)
                .scalar_subquery()
                .label("total_revenue"),
            )
        )
    ).one()

    return {
        "total_products": int(row.total_products),
        "active_products": int(row.active_products),
        "order_counts": {
            "to_be_shipped": int(row.to_be_shipped),
            "shipped": int(row.shipped),
            "delivered": int(row.delivered),
        },
        "total_revenue": row.total_revenue,
    }


async def _fetch_recent_orders(db: AsyncSession, seller_profile_id: UUID) -> list[dict[str, Any]]:
    recent_order_ids = (
        await db.execute(
            select(Orders.id)
            .join(OrderItems, OrderItems.order_id == Orders.id)
            .where(
                OrderItems.seller_profile_id == seller_profile_id,
                Orders.payment_status == PaymentStatus.paid,
            )
            .group_by(Orders.id)
            .order_by(func.max(Orders.created_at).desc())
            .limit(5)
        )
    ).scalars().all()

    if not recent_order_ids:
        return []

    orders_result = await db.execute(
        _seller_order_load_query(seller_profile_id)
        .where(Orders.id.in_(recent_order_ids))
        .order_by(Orders.created_at.desc())
    )
    orders = orders_result.scalars().unique().all()
    return [serialize_seller_order(order, seller_profile_id) for order in orders]


async def _fetch_low_stock_products(db: AsyncSession, seller_profile_id: UUID) -> list[dict[str, Any]]:
    cache_key = seller_low_stock_key(seller_profile_id)
    cached = await seller_cache_get(cache_key)
    if cached is not None:
        return cached

    threshold = settings.SELLER_LOW_STOCK_THRESHOLD
    result = await db.execute(
        select(Products)
        .where(
            Products.seller_profile_id == seller_profile_id,
            Products.is_deleted.is_(False),
            Products.quantity <= threshold,
            Products.quantity >= 0,
        )
        .order_by(Products.quantity.asc(), Products.title.asc())
        .limit(20)
        .options(*seller_product_load_options())
    )
    products = result.scalars().unique().all()
    response = [serialize_product(product) for product in products]
    await seller_cache_set(cache_key, response, ttl_seconds=settings.SELLER_CACHE_LOW_STOCK_TTL)
    return response


async def _build_dashboard_payload(db: AsyncSession, seller_profile_id: UUID) -> dict[str, Any]:
    stats = await _fetch_dashboard_stats(db, seller_profile_id)
    recent_orders = await _fetch_recent_orders(db, seller_profile_id)
    low_stock_products = await _fetch_low_stock_products(db, seller_profile_id)
    return {
        **stats,
        "recent_orders": recent_orders,
        "low_stock_products": low_stock_products,
    }


async def get_seller_dashboard(db: AsyncSession, seller_profile_id: UUID) -> dict[str, Any]:
    cache_key = seller_dashboard_key(seller_profile_id)
    cached = await seller_cache_get(cache_key)
    if cached is not None:
        return cached

    response = await _build_dashboard_payload(db, seller_profile_id)
    await seller_cache_set(cache_key, response, ttl_seconds=settings.SELLER_CACHE_DASHBOARD_TTL)
    return response


async def _fetch_categories(db: AsyncSession) -> list[dict[str, Any]]:
    result = await db.execute(
        select(Categories)
        .where(Categories.is_active.is_(True))
        .order_by(Categories.name.asc())
    )
    return [serialize_category(category) for category in result.scalars().all()]


async def list_seller_categories(db: AsyncSession) -> list[dict[str, Any]]:
    cache_key = seller_categories_key()
    cached = await seller_cache_get(cache_key)
    if cached is not None:
        return cached

    response = await _fetch_categories(db)
    await seller_cache_set(cache_key, response, ttl_seconds=settings.SELLER_CACHE_CATEGORIES_TTL)
    return response


async def _fetch_products_page(
    db: AsyncSession,
    seller_profile_id: UUID,
    *,
    limit: int,
    offset: int,
) -> dict[str, Any]:
    """Count + page IDs in one query, then eager-load only that page."""
    filters = (
        Products.seller_profile_id == seller_profile_id,
        Products.is_deleted.is_(False),
    )
    id_result = await db.execute(
        select(
            Products.id,
            func.count(Products.id).over().label("total_count"),
        )
        .where(*filters)
        .order_by(Products.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = id_result.all()
    if not rows:
        return {"total": 0, "items": []}

    total = int(rows[0].total_count)
    product_ids = [row.id for row in rows]

    products_result = await db.execute(
        select(Products)
        .where(Products.id.in_(product_ids))
        .options(*seller_product_load_options())
    )
    products = products_result.scalars().unique().all()
    id_order = {product_id: index for index, product_id in enumerate(product_ids)}
    products = sorted(products, key=lambda product: id_order.get(getattr(product, "id"), 0))

    return {
        "total": total,
        "items": [serialize_product(product) for product in products],
    }


async def get_seller_product(
    db: AsyncSession,
    seller_profile_id: UUID,
    product_id: UUID,
) -> dict[str, Any]:
    cache_key = seller_product_detail_key(seller_profile_id, product_id)
    cached = await seller_cache_get(cache_key)
    if cached is not None:
        return cached

    result = await db.execute(
        select(Products)
        .where(
            Products.id == product_id,
            Products.seller_profile_id == seller_profile_id,
            Products.is_deleted.is_(False),
        )
        .options(*seller_product_load_options())
    )
    product = result.scalar_one_or_none()
    if product is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Product not found")

    response = serialize_product(product)
    await seller_cache_set(cache_key, response, ttl_seconds=settings.SELLER_CACHE_PRODUCTS_TTL)
    return response


async def list_seller_products(
    db: AsyncSession,
    seller_profile_id: UUID,
    *,
    limit: int = DEFAULT_PRODUCTS_LIMIT,
    offset: int = 0,
) -> dict[str, Any]:
    cache_key = seller_products_key(seller_profile_id, limit, offset)
    cached = await seller_cache_get(cache_key)
    if cached is not None:
        return cached

    response = await _fetch_products_page(db, seller_profile_id, limit=limit, offset=offset)
    await seller_cache_set(cache_key, response, ttl_seconds=settings.SELLER_CACHE_PRODUCTS_TTL)
    return response


async def _populate_seller_home_caches(
    seller_profile_id: UUID,
    *,
    dashboard: dict[str, Any],
    products: dict[str, Any],
    categories: list[dict[str, Any]],
) -> None:
    await seller_cache_set(
        seller_dashboard_key(seller_profile_id),
        dashboard,
        ttl_seconds=settings.SELLER_CACHE_DASHBOARD_TTL,
    )
    await seller_cache_set(
        seller_products_key(seller_profile_id, DEFAULT_PRODUCTS_LIMIT, 0),
        products,
        ttl_seconds=settings.SELLER_CACHE_PRODUCTS_TTL,
    )
    await seller_cache_set(
        seller_categories_key(),
        categories,
        ttl_seconds=settings.SELLER_CACHE_CATEGORIES_TTL,
    )


async def get_seller_bootstrap(db: AsyncSession, seller_profile_id: UUID) -> dict[str, Any]:
    """
    Single first-load payload: dashboard + products page 1 + categories.
    One profile lookup (via router dependency), fewer HTTP round trips from the browser.
    """
    cache_key = seller_bootstrap_key(seller_profile_id)
    cached = await seller_cache_get(cache_key)
    if cached is not None:
        return cached

    dashboard = await _build_dashboard_payload(db, seller_profile_id)
    products = await _fetch_products_page(
        db,
        seller_profile_id,
        limit=DEFAULT_PRODUCTS_LIMIT,
        offset=0,
    )
    categories = await _fetch_categories(db)

    response = {
        "dashboard": dashboard,
        "products": products,
        "categories": categories,
    }
    await seller_cache_set(cache_key, response, ttl_seconds=settings.SELLER_CACHE_BOOTSTRAP_TTL)
    await _populate_seller_home_caches(
        seller_profile_id,
        dashboard=dashboard,
        products=products,
        categories=categories,
    )
    return response
