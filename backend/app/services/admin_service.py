from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.config import settings
from app.models.catalog import Categories, ProductModerationStatus, Products
from app.models.store import SellerProfileStatus, SellerProfiles
from app.models.user import UserRole
from app.services.cache_service import (
    admin_analytics_key,
    admin_categories_key,
    admin_products_moderation_key,
    admin_sellers_key,
    cache_get,
    cache_set,
    invalidate_admin_categories,
    invalidate_admin_product_writes,
    invalidate_admin_seller_writes,
)
from app.services.catalog_service import get_category_or_404, slugify_name


def serialize_admin_seller(profile: SellerProfiles) -> dict[str, Any]:
    user = getattr(profile, "user")
    return {
        "id": getattr(profile, "id"),
        "user_id": getattr(profile, "user_id"),
        "store_name": getattr(profile, "store_name"),
        "status": getattr(profile, "status"),
        "moderation_notes": getattr(profile, "moderation_notes"),
        "full_name": getattr(user, "full_name"),
        "email": getattr(user, "email"),
        "created_at": getattr(profile, "created_at"),
        "updated_at": getattr(profile, "updated_at"),
    }


def serialize_admin_product(product: Products) -> dict[str, Any]:
    seller_profile = getattr(product, "seller_profile")
    category = getattr(product, "category")
    return {
        "id": getattr(product, "id"),
        "title": getattr(product, "title"),
        "moderation_status": getattr(product, "moderation_status"),
        "is_active": bool(getattr(product, "is_active")),
        "quantity": int(getattr(product, "quantity")),
        "seller_name": getattr(seller_profile, "store_name"),
        "category_name": getattr(category, "name"),
        "created_at": getattr(product, "created_at"),
        "updated_at": getattr(product, "updated_at"),
    }


async def _fetch_sellers(db: AsyncSession, *, status: SellerProfileStatus | None = None) -> list[dict[str, Any]]:
    query = select(SellerProfiles).options(joinedload(SellerProfiles.user)).order_by(SellerProfiles.created_at.desc())
    if status is not None:
        query = query.where(SellerProfiles.status == status)
    result = await db.execute(query)
    profiles = result.scalars().all()
    return [serialize_admin_seller(profile) for profile in profiles]


async def list_sellers(db: AsyncSession, *, status: SellerProfileStatus | None = None) -> list[dict[str, Any]]:
    status_value = status.value if status is not None else None
    cache_key = admin_sellers_key(status_value)
    cached = await cache_get(cache_key)
    if cached is not None:
        return cached

    data = await _fetch_sellers(db, status=status)
    await cache_set(cache_key, data, ttl_seconds=settings.ADMIN_CACHE_SELLERS_TTL)
    return data


async def moderate_seller(
    db: AsyncSession,
    seller_profile_id: UUID,
    *,
    status: SellerProfileStatus,
    moderation_notes: str | None,
) -> dict[str, Any]:
    result = await db.execute(
        select(SellerProfiles).where(SellerProfiles.id == seller_profile_id).options(joinedload(SellerProfiles.user))
    )
    profile = result.scalar_one_or_none()
    if profile is None:
        raise HTTPException(status_code=404, detail="Seller profile not found")

    user = getattr(profile, "user")
    if getattr(user, "role") != UserRole.seller:
        raise HTTPException(status_code=400, detail="User is not registered as a seller")

    setattr(profile, "status", status)
    setattr(profile, "moderation_notes", moderation_notes.strip() if moderation_notes else None)
    setattr(profile, "approved_at", datetime.now(UTC) if status == SellerProfileStatus.approved else None)
    setattr(profile, "rejected_at", datetime.now(UTC) if status == SellerProfileStatus.rejected else None)

    await db.commit()
    await invalidate_admin_seller_writes()
    return serialize_admin_seller(profile)


async def create_category(db: AsyncSession, *, name: str) -> dict[str, Any]:
    slug = slugify_name(name)
    existing = await db.execute(
        select(Categories).where((Categories.name == name.strip()) | (Categories.slug == slug))
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=400, detail="Category already exists")

    category = Categories(name=name.strip(), slug=slug)
    db.add(category)
    await db.commit()
    await db.refresh(category)
    await invalidate_admin_categories()
    return {
        "id": getattr(category, "id"),
        "name": getattr(category, "name"),
        "slug": getattr(category, "slug"),
        "is_active": bool(getattr(category, "is_active")),
        "created_at": getattr(category, "created_at"),
        "updated_at": getattr(category, "updated_at"),
    }


async def _fetch_categories(db: AsyncSession) -> list[dict[str, Any]]:
    result = await db.execute(select(Categories).order_by(Categories.name.asc()))
    categories = result.scalars().all()
    return [
        {
            "id": getattr(category, "id"),
            "name": getattr(category, "name"),
            "slug": getattr(category, "slug"),
            "is_active": bool(getattr(category, "is_active")),
            "created_at": getattr(category, "created_at"),
            "updated_at": getattr(category, "updated_at"),
        }
        for category in categories
    ]


async def list_categories(db: AsyncSession) -> list[dict[str, Any]]:
    cache_key = admin_categories_key()
    cached = await cache_get(cache_key)
    if cached is not None:
        return cached

    data = await _fetch_categories(db)
    await cache_set(cache_key, data, ttl_seconds=settings.ADMIN_CACHE_CATEGORIES_TTL)
    return data


async def update_category(
    db: AsyncSession,
    category_id: UUID,
    *,
    name: str | None,
    is_active: bool | None,
) -> dict[str, Any]:
    category = await get_category_or_404(db, category_id)

    if name:
        slug = slugify_name(name)
        duplicate = await db.execute(
            select(Categories).where(
                Categories.id != category_id,
                (Categories.name == name.strip()) | (Categories.slug == slug),
            )
        )
        if duplicate.scalar_one_or_none() is not None:
            raise HTTPException(status_code=400, detail="Category already exists")
        setattr(category, "name", name.strip())
        setattr(category, "slug", slug)

    if is_active is not None:
        setattr(category, "is_active", is_active)

    await db.commit()
    await invalidate_admin_categories()
    return {
        "id": getattr(category, "id"),
        "name": getattr(category, "name"),
        "slug": getattr(category, "slug"),
        "is_active": bool(getattr(category, "is_active")),
        "created_at": getattr(category, "created_at"),
        "updated_at": getattr(category, "updated_at"),
    }


async def _fetch_products_for_moderation(db: AsyncSession) -> list[dict[str, Any]]:
    result = await db.execute(
        select(Products)
        .where(Products.is_deleted.is_(False))
        .options(joinedload(Products.category), joinedload(Products.seller_profile))
        .order_by(Products.created_at.desc())
    )
    products = result.scalars().all()
    return [serialize_admin_product(product) for product in products]


async def list_products_for_moderation(db: AsyncSession) -> list[dict[str, Any]]:
    cache_key = admin_products_moderation_key()
    cached = await cache_get(cache_key)
    if cached is not None:
        return cached

    data = await _fetch_products_for_moderation(db)
    await cache_set(cache_key, data, ttl_seconds=settings.ADMIN_CACHE_PRODUCTS_TTL)
    return data


async def moderate_product(
    db: AsyncSession,
    product_id: UUID,
    *,
    moderation_status: ProductModerationStatus,
    is_active: bool | None,
) -> dict[str, Any]:
    result = await db.execute(
        select(Products)
        .where(Products.id == product_id, Products.is_deleted.is_(False))
        .options(joinedload(Products.category), joinedload(Products.seller_profile))
    )
    product = result.scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    setattr(product, "moderation_status", moderation_status)
    if moderation_status in {ProductModerationStatus.hidden, ProductModerationStatus.rejected}:
        setattr(product, "is_active", False)
    elif is_active is not None and int(getattr(product, "quantity")) > 0:
        setattr(product, "is_active", is_active)

    await db.commit()
    await invalidate_admin_product_writes()
    return serialize_admin_product(product)


async def _fetch_platform_analytics(db: AsyncSession) -> dict[str, Any]:
    query = text("""
        WITH
        user_counts AS (
            SELECT COUNT(*) as total_users FROM users
        ),
        seller_stats AS (
            SELECT
                COUNT(*) as total_sellers,
                COUNT(CASE WHEN status = 'approved' THEN 1 END) as approved_sellers
            FROM seller_profiles
        ),
        product_stats AS (
            SELECT
                COUNT(*) as total_products,
                COUNT(CASE
                    WHEN is_active = true AND quantity > 0 AND moderation_status = 'approved'
                    THEN 1
                END) as active_products,
                COUNT(CASE
                    WHEN moderation_status = 'pending'
                    THEN 1
                END) as pending_products
            FROM products
            WHERE is_deleted = false
        ),
        order_stats AS (
            SELECT
                COUNT(*) as total_orders,
                COALESCE(SUM(total_amount), 0) as gross_revenue
            FROM orders
            WHERE payment_status = 'paid'
        )
        SELECT
            (SELECT total_users FROM user_counts) as total_users,
            (SELECT total_sellers FROM seller_stats) as total_sellers,
            (SELECT approved_sellers FROM seller_stats) as approved_sellers,
            (SELECT total_products FROM product_stats) as total_products,
            (SELECT active_products FROM product_stats) as active_products,
            (SELECT pending_products FROM product_stats) as pending_products,
            (SELECT total_orders FROM order_stats) as total_orders,
            (SELECT gross_revenue FROM order_stats) as gross_revenue
    """)

    result = await db.execute(query)
    row = result.one()

    return {
        "total_users": int(row.total_users),
        "total_sellers": int(row.total_sellers),
        "approved_sellers": int(row.approved_sellers),
        "total_products": int(row.total_products),
        "active_products": int(row.active_products),
        "pending_products": int(row.pending_products),
        "total_orders": int(row.total_orders),
        "gross_revenue": Decimal(str(row.gross_revenue)),
    }


async def get_platform_analytics(db: AsyncSession) -> dict[str, Any]:
    cache_key = admin_analytics_key()
    cached = await cache_get(cache_key)
    if cached is not None:
        return cached

    data = await _fetch_platform_analytics(db)
    await cache_set(cache_key, data, ttl_seconds=settings.ADMIN_CACHE_ANALYTICS_TTL)
    return data


async def warm_platform_analytics_cache(db: AsyncSession) -> None:
    """Refresh analytics in Redis so TTL expiry rarely causes slow admin loads."""
    if not settings.ADMIN_CACHE_ENABLED:
        return
    data = await _fetch_platform_analytics(db)
    await cache_set(admin_analytics_key(), data, ttl_seconds=settings.ADMIN_CACHE_ANALYTICS_TTL)
