from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.config import settings
from app.models.catalog import Categories, ProductImages, ProductModerationStatus, Products
from app.models.comment import ProductComments
from app.models.store import SellerProfileStatus, SellerProfiles
from app.models.user import Users
from app.services.cache_service import (
    consumer_cache_get,
    consumer_cache_set,
    consumer_product_detail_key,
    consumer_products_key,
    invalidate_admin_product_writes,
    invalidate_consumer_products,
    invalidate_seller_product_writes,
)


def slugify_name(value: str) -> str:
    slug = "".join(char.lower() if char.isalnum() else "-" for char in value).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug or "category"


def product_load_options():
    return (
        selectinload(Products.images),
        joinedload(Products.category),
        joinedload(Products.seller_profile).joinedload(SellerProfiles.user),
    )


def seller_product_load_options():
    """Lighter eager load for seller panel — skips consumer user join on own products."""
    return (
        selectinload(Products.images),
        joinedload(Products.category),
        joinedload(Products.seller_profile),
    )


def product_detail_load_options():
    return (
        *product_load_options(),
        selectinload(Products.comments)
        .joinedload(ProductComments.user),
        selectinload(Products.comments)
        .selectinload(ProductComments.replies)
        .joinedload(ProductComments.user),
    )


def serialize_category(category: Categories) -> dict[str, Any]:
    return {
        "id": getattr(category, "id"),
        "name": getattr(category, "name"),
        "slug": getattr(category, "slug"),
        "is_active": bool(getattr(category, "is_active")),
        "created_at": getattr(category, "created_at"),
        "updated_at": getattr(category, "updated_at"),
    }


def serialize_seller_profile(profile: SellerProfiles) -> dict[str, Any]:
    seller_user = getattr(profile, "user", None)
    return {
        "id": getattr(profile, "id"),
        "store_name": getattr(profile, "store_name"),
        "bio": getattr(profile, "bio"),
        "status": getattr(profile, "status").value,
        "owner_name": getattr(seller_user, "full_name", None),
        "owner_username": getattr(seller_user, "username", None),
    }


def serialize_product_image(image: ProductImages) -> dict[str, Any]:
    return {
        "id": getattr(image, "id"),
        "image_url": getattr(image, "image_url"),
        "alt_text": getattr(image, "alt_text"),
        "sort_order": int(getattr(image, "sort_order")),
        "created_at": getattr(image, "created_at"),
    }


def serialize_product(product: Products) -> dict[str, Any]:
    images = sorted(list(getattr(product, "images", [])), key=lambda image: getattr(image, "sort_order"))
    seller_profile = getattr(product, "seller_profile")
    return {
        "id": getattr(product, "id"),
        "title": getattr(product, "title"),
        "description": getattr(product, "description"),
        "price": getattr(product, "price"),
        "quantity": int(getattr(product, "quantity")),
        "is_active": bool(getattr(product, "is_active")),
        "is_deleted": bool(getattr(product, "is_deleted")),
        "moderation_status": getattr(product, "moderation_status").value,
        "category": serialize_category(getattr(product, "category")),
        "seller": {
            "id": getattr(seller_profile, "id"),
            "store_name": getattr(seller_profile, "store_name"),
            "status": getattr(seller_profile, "status").value,
        },
        "images": [serialize_product_image(image) for image in images],
        "created_at": getattr(product, "created_at"),
        "updated_at": getattr(product, "updated_at"),
    }


def serialize_comment_author(user: Users) -> dict[str, Any]:
    return {
        "id": getattr(user, "id"),
        "full_name": getattr(user, "full_name"),
        "username": getattr(user, "username"),
    }


def serialize_product_comment_reply(comment: ProductComments) -> dict[str, Any]:
    return {
        "id": getattr(comment, "id"),
        "body": getattr(comment, "body"),
        "author": serialize_comment_author(getattr(comment, "user")),
        "created_at": getattr(comment, "created_at"),
        "updated_at": getattr(comment, "updated_at"),
    }


def serialize_product_comment(comment: ProductComments) -> dict[str, Any]:
    replies = sorted(list(getattr(comment, "replies", [])), key=lambda item: getattr(item, "created_at"))
    return {
        "id": getattr(comment, "id"),
        "body": getattr(comment, "body"),
        "author": serialize_comment_author(getattr(comment, "user")),
        "replies": [serialize_product_comment_reply(reply) for reply in replies],
        "created_at": getattr(comment, "created_at"),
        "updated_at": getattr(comment, "updated_at"),
    }


def serialize_product_detail(product: Products) -> dict[str, Any]:
    product_data = serialize_product(product)
    product_data["seller"] = serialize_seller_profile(getattr(product, "seller_profile"))
    top_level_comments = sorted(
        [
            comment
            for comment in list(getattr(product, "comments", []))
            if getattr(comment, "parent_comment_id") is None
        ],
        key=lambda item: getattr(item, "created_at"),
        reverse=True,
    )
    product_data["comments"] = [serialize_product_comment(comment) for comment in top_level_comments]
    product_data["comment_count"] = len(top_level_comments)
    return product_data


def _public_product_query() -> Select[tuple[Products]]:
    return (
        select(Products)
        .join(Products.category)
        .join(Products.seller_profile)
        .join(SellerProfiles.user)
        .where(
            Products.is_deleted.is_(False),
            Products.is_active.is_(True),
            Products.quantity > 0,
            Products.moderation_status == ProductModerationStatus.approved,
            Categories.is_active.is_(True),
            SellerProfiles.is_active.is_(True),
            SellerProfiles.status == SellerProfileStatus.approved,
            Users.is_active.is_(True),
        )
        .options(*product_load_options())
    )


async def get_category_or_404(db: AsyncSession, category_id: UUID) -> Categories:
    result = await db.execute(select(Categories).where(Categories.id == category_id))
    category = result.scalar_one_or_none()
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")
    return category


async def get_seller_profile_for_user(
    db: AsyncSession,
    user_id: UUID,
    *,
    require_approved: bool = True,
) -> SellerProfiles:
    result = await db.execute(
        select(SellerProfiles)
        .where(SellerProfiles.user_id == user_id, SellerProfiles.is_active.is_(True))
        .options(joinedload(SellerProfiles.user))
    )
    profile = result.scalar_one_or_none()
    if profile is None:
        raise HTTPException(status_code=404, detail="Seller profile not found")

    if require_approved and getattr(profile, "status") != SellerProfileStatus.approved:
        raise HTTPException(status_code=403, detail="Seller account is awaiting admin approval")

    return profile


async def get_seller_profile_by_id(
    db: AsyncSession,
    seller_profile_id: UUID,
    *,
    require_approved: bool = True,
) -> SellerProfiles:
    result = await db.execute(
        select(SellerProfiles)
        .where(SellerProfiles.id == seller_profile_id, SellerProfiles.is_active.is_(True))
    )
    profile = result.scalar_one_or_none()
    if profile is None:
        raise HTTPException(status_code=404, detail="Seller profile not found")

    if require_approved and getattr(profile, "status") != SellerProfileStatus.approved:
        raise HTTPException(status_code=403, detail="Seller account is awaiting admin approval")

    return profile


async def get_owned_product_or_404(db: AsyncSession, seller_profile_id: UUID, product_id: UUID) -> Products:
    result = await db.execute(
        select(Products)
        .where(
            Products.id == product_id,
            Products.seller_profile_id == seller_profile_id,
            Products.is_deleted.is_(False),
        )
        .options(*product_load_options())
    )
    product = result.scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


async def get_product_comment_or_404(db: AsyncSession, product_id: UUID, comment_id: UUID) -> ProductComments:
    result = await db.execute(
        select(ProductComments)
        .where(ProductComments.id == comment_id, ProductComments.product_id == product_id)
        .options(
            selectinload(ProductComments.user),
            selectinload(ProductComments.replies).selectinload(ProductComments.user),
        )
    )
    comment = result.scalar_one_or_none()
    if comment is None:
        raise HTTPException(status_code=404, detail="Comment not found")
    return comment


def _sync_inventory_state(product: Products) -> None:
    if int(getattr(product, "quantity")) <= 0:
        setattr(product, "quantity", 0)
        setattr(product, "is_active", False)


async def create_product(
    db: AsyncSession,
    seller_profile: SellerProfiles,
    *,
    title: str,
    description: str,
    price: Decimal,
    quantity: int,
    category_id: UUID,
) -> dict[str, Any]:
    category = await get_category_or_404(db, category_id)
    if not bool(getattr(category, "is_active")):
        raise HTTPException(status_code=400, detail="Category is inactive")

    product = Products(
        seller_profile_id=getattr(seller_profile, "id"),
        category_id=category_id,
        title=title.strip(),
        description=description.strip(),
        price=price,
        quantity=quantity,
    )
    _sync_inventory_state(product)
    db.add(product)
    await db.flush()
    product_id = getattr(product, "id")
    await db.commit()
    product = await get_owned_product_or_404(db, getattr(seller_profile, "id"), product_id)
    await invalidate_seller_product_writes(getattr(seller_profile, "id"))
    await invalidate_consumer_products()
    await invalidate_admin_product_writes()
    return serialize_product(product)


async def update_product(
    db: AsyncSession,
    seller_profile_id: UUID,
    product_id: UUID,
    *,
    title: str,
    description: str,
    price: Decimal,
    quantity: int,
    category_id: UUID,
) -> dict[str, Any]:
    product = await get_owned_product_or_404(db, seller_profile_id, product_id)
    category = await get_category_or_404(db, category_id)
    if not bool(getattr(category, "is_active")):
        raise HTTPException(status_code=400, detail="Category is inactive")

    setattr(product, "title", title.strip())
    setattr(product, "description", description.strip())
    setattr(product, "price", price)
    setattr(product, "quantity", quantity)
    setattr(product, "category_id", category_id)
    if quantity > 0 and getattr(product, "moderation_status") == ProductModerationStatus.approved:
        setattr(product, "is_active", True)
    _sync_inventory_state(product)

    await db.commit()
    product = await get_owned_product_or_404(db, seller_profile_id, product_id)
    await invalidate_seller_product_writes(seller_profile_id)
    await invalidate_consumer_products()
    await invalidate_admin_product_writes()
    return serialize_product(product)


async def toggle_product(db: AsyncSession, seller_profile_id: UUID, product_id: UUID) -> dict[str, Any]:
    product = await get_owned_product_or_404(db, seller_profile_id, product_id)
    current_status = getattr(product, "moderation_status")
    if current_status in {ProductModerationStatus.hidden, ProductModerationStatus.rejected}:
        raise HTTPException(status_code=400, detail="Product is blocked by admin moderation")

    if int(getattr(product, "quantity")) <= 0:
        raise HTTPException(status_code=400, detail="Out-of-stock products cannot be reactivated")

    setattr(product, "is_active", not bool(getattr(product, "is_active")))
    await db.commit()
    product = await get_owned_product_or_404(db, seller_profile_id, product_id)
    await invalidate_seller_product_writes(seller_profile_id)
    await invalidate_consumer_products()
    await invalidate_admin_product_writes()
    return serialize_product(product)


async def soft_delete_product(db: AsyncSession, seller_profile_id: UUID, product_id: UUID) -> None:
    product = await get_owned_product_or_404(db, seller_profile_id, product_id)
    setattr(product, "is_deleted", True)
    setattr(product, "is_active", False)
    await db.commit()
    await invalidate_seller_product_writes(seller_profile_id)
    await invalidate_consumer_products()
    await invalidate_admin_product_writes()


async def add_product_image(
    db: AsyncSession,
    seller_profile_id: UUID,
    product_id: UUID,
    *,
    image_url: str,
    alt_text: str | None,
    sort_order: int,
) -> dict[str, Any]:
    product = await get_owned_product_or_404(db, seller_profile_id, product_id)
    image = ProductImages(
        product_id=getattr(product, "id"),
        image_url=image_url.strip(),
        alt_text=alt_text.strip() if alt_text else None,
        sort_order=sort_order,
    )
    db.add(image)
    await db.commit()
    await db.refresh(image)
    await invalidate_seller_product_writes(seller_profile_id)
    await invalidate_consumer_products()
    return serialize_product_image(image)


async def delete_product_image(
    db: AsyncSession,
    seller_profile_id: UUID,
    product_id: UUID,
    image_id: UUID,
) -> None:
    product = await get_owned_product_or_404(db, seller_profile_id, product_id)
    images = list(getattr(product, "images", []))
    image = next((item for item in images if getattr(item, "id") == image_id), None)
    if image is None:
        raise HTTPException(status_code=404, detail="Product image not found")
    await db.delete(image)
    await db.commit()
    await invalidate_seller_product_writes(seller_profile_id)
    await invalidate_consumer_products()


async def list_public_products(
    db: AsyncSession,
    *,
    search: str | None,
    category_id: UUID | None,
    seller_id: UUID | None,
    sort_by: str,
    sort_order: str,
    limit: int,
    offset: int,
    randomize: bool,
) -> dict[str, Any]:
    cache_key: str | None = None
    if not randomize:
        cache_key = consumer_products_key(
            search, category_id, seller_id, sort_by, sort_order, limit, offset, randomize,
        )
        cached = await consumer_cache_get(cache_key)
        if cached is not None:
            return cached

    # Phase 1: single lightweight query to get filtered IDs + total via window function
    id_query = (
        select(
            Products.id,
            func.count(Products.id).over().label("total_count"),
        )
        .join(Products.category)
        .join(Products.seller_profile)
        .join(SellerProfiles.user)
        .where(
            Products.is_deleted.is_(False),
            Products.is_active.is_(True),
            Products.quantity > 0,
            Products.moderation_status == ProductModerationStatus.approved,
            Categories.is_active.is_(True),
            SellerProfiles.is_active.is_(True),
            SellerProfiles.status == SellerProfileStatus.approved,
            Users.is_active.is_(True),
        )
    )

    if search:
        like_term = f"%{search.strip()}%"
        id_query = id_query.where(
            or_(Products.title.ilike(like_term), Products.description.ilike(like_term))
        )
    if category_id:
        id_query = id_query.where(Products.category_id == category_id)
    if seller_id:
        id_query = id_query.where(Products.seller_profile_id == seller_id)

    if randomize:
        id_query = id_query.order_by(func.random())
    else:
        sort_column = {
            "created_at": Products.created_at,
            "price": Products.price,
            "title": Products.title,
        }.get(sort_by, Products.created_at)
        id_query = id_query.order_by(
            sort_column.desc() if sort_order.lower() == "desc" else sort_column.asc()
        )

    id_result = await db.execute(id_query.offset(offset).limit(limit))
    rows = id_result.all()

    if not rows:
        result = {"total": 0, "items": []}
        if cache_key is not None:
            await consumer_cache_set(cache_key, result, ttl_seconds=settings.CONSUMER_CACHE_PRODUCTS_TTL)
        return result

    total = int(rows[0].total_count)
    product_ids = [row.id for row in rows]

    # Phase 2: fetch full ORM objects with eager loading only for the paginated IDs
    products_result = await db.execute(
        select(Products)
        .where(Products.id.in_(product_ids))
        .options(*product_load_options())
    )
    products = products_result.scalars().unique().all()

    id_order = {pid: idx for idx, pid in enumerate(product_ids)}
    products = sorted(products, key=lambda p: id_order.get(getattr(p, "id"), 0))

    result = {"total": total, "items": [serialize_product(product) for product in products]}

    if cache_key is not None:
        await consumer_cache_set(cache_key, result, ttl_seconds=settings.CONSUMER_CACHE_PRODUCTS_TTL)

    return result


async def get_public_product_or_404(db: AsyncSession, product_id: UUID) -> dict[str, Any]:
    result = await db.execute(_public_product_query().where(Products.id == product_id))
    product = result.scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return serialize_product(product)


async def get_public_product_detail_or_404(db: AsyncSession, product_id: UUID) -> dict[str, Any]:
    cache_key = consumer_product_detail_key(product_id)
    cached = await consumer_cache_get(cache_key)
    if cached is not None:
        return cached

    result = await db.execute(
        _public_product_query().where(Products.id == product_id).options(*product_detail_load_options())
    )
    product = result.scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    detail = serialize_product_detail(product)
    await consumer_cache_set(cache_key, detail, ttl_seconds=settings.CONSUMER_CACHE_PRODUCT_DETAIL_TTL)
    return detail


async def get_sellable_product_or_404(db: AsyncSession, product_id: UUID) -> Products:
    result = await db.execute(_public_product_query().where(Products.id == product_id))
    product = result.scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="Product is unavailable")
    return product


async def get_cart_eligible_product_or_404(db: AsyncSession, product_id: UUID) -> Products:
    """Lightweight sellability check for cart writes (single seller join, no category/user joins)."""
    result = await db.execute(
        select(Products)
        .join(Products.seller_profile)
        .where(
            Products.id == product_id,
            Products.is_deleted.is_(False),
            Products.is_active.is_(True),
            Products.quantity > 0,
            Products.moderation_status == ProductModerationStatus.approved,
            SellerProfiles.is_active.is_(True),
            SellerProfiles.status == SellerProfileStatus.approved,
        )
        .options(selectinload(Products.images))
    )
    product = result.scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="Product is unavailable")
    return product


async def create_product_comment(
    db: AsyncSession,
    consumer_id: UUID,
    product_id: UUID,
    *,
    body: str,
) -> dict[str, Any]:
    product = await get_sellable_product_or_404(db, product_id)
    cleaned_body = body.strip()
    if len(cleaned_body) < 2:
        raise HTTPException(status_code=400, detail="Comment must contain at least 2 non-space characters")

    comment = ProductComments(
        product_id=getattr(product, "id"),
        user_id=consumer_id,
        body=cleaned_body,
    )
    db.add(comment)
    await db.flush()
    comment_id = getattr(comment, "id")
    await db.commit()
    comment = await get_product_comment_or_404(db, getattr(product, "id"), comment_id)
    return serialize_product_comment(comment)


async def create_product_comment_reply(
    db: AsyncSession,
    seller_profile: SellerProfiles,
    product_id: UUID,
    comment_id: UUID,
    *,
    body: str,
) -> dict[str, Any]:
    product = await get_owned_product_or_404(db, getattr(seller_profile, "id"), product_id)
    comment = await get_product_comment_or_404(db, getattr(product, "id"), comment_id)
    if getattr(comment, "parent_comment_id") is not None:
        raise HTTPException(status_code=400, detail="Replies can only be added to customer comments")

    cleaned_body = body.strip()
    if len(cleaned_body) < 2:
        raise HTTPException(status_code=400, detail="Reply must contain at least 2 non-space characters")

    reply = ProductComments(
        product_id=getattr(product, "id"),
        user_id=getattr(seller_profile, "user_id"),
        parent_comment_id=getattr(comment, "id"),
        body=cleaned_body,
    )
    db.add(reply)
    await db.flush()
    reply_id = getattr(reply, "id")
    await db.commit()
    reply = await get_product_comment_or_404(db, getattr(product, "id"), reply_id)
    return serialize_product_comment_reply(reply)
