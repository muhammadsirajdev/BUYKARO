from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.config import settings
from app.models.cart import CartItems, Carts
from app.models.catalog import Products
from app.services.cache_service import (
    consumer_cache_get,
    consumer_cache_set,
    consumer_cart_key,
    invalidate_consumer_cart,
)
from app.services.catalog_service import get_cart_eligible_product_or_404, get_sellable_product_or_404


def _cart_load_query(consumer_id: UUID):
    return (
        select(Carts)
        .where(Carts.consumer_id == consumer_id)
        .options(
            selectinload(Carts.items)
            .joinedload(CartItems.product)
            .selectinload(Products.images)
        )
    )


async def get_or_create_cart(db: AsyncSession, consumer_id: UUID) -> Carts:
    result = await db.execute(_cart_load_query(consumer_id))
    cart = result.scalar_one_or_none()
    if cart is not None:
        return cart

    cart = Carts(consumer_id=consumer_id)
    db.add(cart)
    await db.flush()
    await db.refresh(cart, attribute_names=["id", "consumer_id", "updated_at"])
    # Load relationships in a single intentional query
    result = await db.execute(_cart_load_query(consumer_id))
    return result.scalar_one()


def build_cart_response(cart: Carts) -> dict[str, Any]:
    items_payload: list[dict[str, Any]] = []
    subtotal = Decimal("0.00")
    total_items = 0

    for item in list(getattr(cart, "items", [])):
        product = getattr(item, "product")
        images = sorted(list(getattr(product, "images", [])), key=lambda image: getattr(image, "sort_order"))
        line_total = getattr(item, "unit_price") * getattr(item, "quantity")
        subtotal += line_total
        total_items += int(getattr(item, "quantity"))
        items_payload.append(
            {
                "product_id": getattr(product, "id"),
                "title": getattr(product, "title"),
                "quantity": int(getattr(item, "quantity")),
                "unit_price": getattr(item, "unit_price"),
                "line_total": line_total,
                "available_quantity": int(getattr(product, "quantity")),
                "image_url": getattr(images[0], "image_url") if images else None,
            }
        )

    return {
        "id": getattr(cart, "id"),
        "consumer_id": getattr(cart, "consumer_id"),
        "items": items_payload,
        "total_items": total_items,
        "subtotal": subtotal,
        "updated_at": getattr(cart, "updated_at"),
    }


async def get_cart_response(db: AsyncSession, consumer_id: UUID) -> dict[str, Any]:
    cache_key = consumer_cart_key(consumer_id)
    cached = await consumer_cache_get(cache_key)
    if cached is not None:
        return cached

    cart = await get_or_create_cart(db, consumer_id)
    response = build_cart_response(cart)
    await consumer_cache_set(cache_key, response, ttl_seconds=settings.CONSUMER_CACHE_CART_TTL)
    return response


async def _commit_cart_and_respond(db: AsyncSession, consumer_id: UUID, cart: Carts) -> dict[str, Any]:
    """Persist cart changes and return the built response without reloading from DB."""
    await db.commit()
    await invalidate_consumer_cart(consumer_id)
    response = build_cart_response(cart)
    await consumer_cache_set(
        consumer_cart_key(consumer_id),
        response,
        ttl_seconds=settings.CONSUMER_CACHE_CART_TTL,
    )
    return response


async def add_cart_item(
    db: AsyncSession,
    consumer_id: UUID,
    *,
    product_id: UUID,
    quantity: int,
) -> dict[str, Any]:
    cart = await get_or_create_cart(db, consumer_id)

    existing_item = next(
        (item for item in list(getattr(cart, "items", [])) if getattr(item, "product_id") == product_id),
        None,
    )
    product = getattr(existing_item, "product", None) if existing_item is not None else None
    if product is None:
        product = await get_cart_eligible_product_or_404(db, product_id)

    if quantity > int(getattr(product, "quantity")):
        raise HTTPException(status_code=400, detail="Requested quantity is not available")
    if existing_item is None:
        existing_item = CartItems(
            cart_id=getattr(cart, "id"),
            product_id=product_id,
            quantity=quantity,
            unit_price=getattr(product, "price"),
        )
        db.add(existing_item)
        setattr(existing_item, "product", product)
        if existing_item not in list(getattr(cart, "items", [])):
            cart.items.append(existing_item)
    else:
        new_quantity = int(getattr(existing_item, "quantity")) + quantity
        if new_quantity > int(getattr(product, "quantity")):
            raise HTTPException(status_code=400, detail="Requested quantity is not available")
        setattr(existing_item, "quantity", new_quantity)
        setattr(existing_item, "unit_price", getattr(product, "price"))

    return await _commit_cart_and_respond(db, consumer_id, cart)


async def update_cart_item(
    db: AsyncSession,
    consumer_id: UUID,
    *,
    product_id: UUID,
    quantity: int,
) -> dict[str, Any]:
    cart = await get_or_create_cart(db, consumer_id)

    item = next(
        (cart_item for cart_item in list(getattr(cart, "items", [])) if getattr(cart_item, "product_id") == product_id),
        None,
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Cart item not found")

    product = getattr(item, "product", None)
    if product is None:
        product = await get_sellable_product_or_404(db, product_id)

    if quantity > int(getattr(product, "quantity")):
        raise HTTPException(status_code=400, detail="Requested quantity is not available")

    setattr(item, "quantity", quantity)
    setattr(item, "unit_price", getattr(product, "price"))
    return await _commit_cart_and_respond(db, consumer_id, cart)


async def remove_cart_item(db: AsyncSession, consumer_id: UUID, *, product_id: UUID) -> None:
    cart = await get_or_create_cart(db, consumer_id)
    item = next(
        (cart_item for cart_item in list(getattr(cart, "items", [])) if getattr(cart_item, "product_id") == product_id),
        None,
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Cart item not found")

    if item in list(getattr(cart, "items", [])):
        cart.items.remove(item)
    await db.delete(item)
    await _commit_cart_and_respond(db, consumer_id, cart)
