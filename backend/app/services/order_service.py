from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.config import settings
from app.models.order import OrderItems, Orders, OrderStatus, PaymentStatus
from app.models.store import SellerProfiles
from app.services.address_service import serialize_address
from app.services.cache_service import (
    consumer_cache_get,
    consumer_cache_set,
    consumer_order_detail_key,
    consumer_orders_key,
    invalidate_consumer_orders,
    invalidate_seller_order_writes,
    seller_cache_get,
    seller_cache_set,
    seller_order_detail_key,
    seller_orders_key,
)


def _order_load_query():
    return select(Orders).options(
        joinedload(Orders.consumer),
        joinedload(Orders.delivery_address),
        selectinload(Orders.items)
        .joinedload(OrderItems.seller_profile)
        .joinedload(SellerProfiles.user),
    )


def _seller_order_load_query(seller_profile_id: UUID):
    return select(Orders).options(
        joinedload(Orders.consumer),
        joinedload(Orders.delivery_address),
        selectinload(Orders.items.and_(OrderItems.seller_profile_id == seller_profile_id)),
    )


def _serialize_address_snapshot(order: Orders) -> dict[str, Any] | None:
    address = getattr(order, "delivery_address", None)
    if address is None:
        return None
    return {
        "id": getattr(address, "id"),
        "full_name": getattr(address, "full_name"),
        "phone": getattr(address, "phone"),
        "address_line_1": getattr(address, "address_line_1"),
        "address_line_2": getattr(address, "address_line_2"),
        "city": getattr(address, "city"),
        "state": getattr(address, "state"),
        "postal_code": getattr(address, "postal_code"),
        "country": getattr(address, "country"),
    }


def _serialize_order_item(item: OrderItems) -> dict[str, Any]:
    seller_profile = getattr(item, "seller_profile")
    seller_user = getattr(seller_profile, "user", None)
    seller_name = getattr(seller_profile, "store_name", None) or getattr(seller_user, "full_name", "Seller")
    return {
        "id": getattr(item, "id"),
        "product_id": getattr(item, "product_id"),
        "product_title": getattr(item, "product_title"),
        "quantity": int(getattr(item, "quantity")),
        "unit_price": getattr(item, "unit_price"),
        "total_price": getattr(item, "total_price"),
        "seller_name": seller_name,
        "status": getattr(item, "status").value if hasattr(getattr(item, "status"), "value") else getattr(item, "status"),
    }


def serialize_consumer_order(order: Orders) -> dict[str, Any]:
    payment_status = getattr(order, "payment_status")
    status = getattr(order, "status")
    return {
        "id": getattr(order, "id"),
        "order_number": getattr(order, "order_number"),
        "status": status.value if hasattr(status, "value") else status,
        "payment_status": payment_status.value if hasattr(payment_status, "value") else payment_status,
        "subtotal": getattr(order, "subtotal"),
        "courier_charge": getattr(order, "courier_charge"),
        "total_amount": getattr(order, "total_amount"),
        "items": [_serialize_order_item(item) for item in list(getattr(order, "items", []))],
        "address": _serialize_address_snapshot(order),
        "paid_at": getattr(order, "paid_at"),
        "created_at": getattr(order, "created_at"),
        "updated_at": getattr(order, "updated_at"),
    }


def serialize_seller_order(order: Orders, seller_profile_id: UUID) -> dict[str, Any]:
    consumer = getattr(order, "consumer")
    seller_items = [
        item
        for item in list(getattr(order, "items", []))
        if getattr(item, "seller_profile_id") == seller_profile_id
    ]
    seller_subtotal = sum((getattr(item, "total_price") for item in seller_items), start=0)
    payment_status = getattr(order, "payment_status")
    status = getattr(order, "status")
    return {
        "id": getattr(order, "id"),
        "order_number": getattr(order, "order_number"),
        "consumer_id": getattr(order, "consumer_id"),
        "consumer_name": getattr(consumer, "full_name"),
        "status": status.value if hasattr(status, "value") else status,
        "payment_status": payment_status.value if hasattr(payment_status, "value") else payment_status,
        "subtotal": seller_subtotal,
        "courier_charge": getattr(order, "courier_charge"),
        "total_amount": getattr(order, "total_amount"),
        "items": [
            {
                "id": getattr(item, "id"),
                "product_id": getattr(item, "product_id"),
                "product_title": getattr(item, "product_title"),
                "quantity": int(getattr(item, "quantity")),
                "unit_price": getattr(item, "unit_price"),
                "total_price": getattr(item, "total_price"),
                "status": getattr(item, "status").value if hasattr(getattr(item, "status"), "value") else getattr(item, "status"),
            }
            for item in seller_items
        ],
        "address": _serialize_address_snapshot(order),
        "paid_at": getattr(order, "paid_at"),
        "created_at": getattr(order, "created_at"),
        "updated_at": getattr(order, "updated_at"),
    }


def sync_order_status(order: Orders) -> None:
    statuses = [getattr(item, "status") for item in list(getattr(order, "items", []))]
    if not statuses:
        return

    unique_statuses = set(statuses)
    if unique_statuses == {OrderStatus.cancelled}:
        setattr(order, "status", OrderStatus.cancelled)
    elif unique_statuses == {OrderStatus.delivered}:
        setattr(order, "status", OrderStatus.delivered)
    elif unique_statuses.issubset({OrderStatus.shipped, OrderStatus.delivered}):
        setattr(order, "status", OrderStatus.shipped)
    elif OrderStatus.to_be_shipped in unique_statuses:
        setattr(order, "status", OrderStatus.to_be_shipped)


async def list_consumer_orders(
    db: AsyncSession,
    consumer_id: UUID,
    *,
    limit: int = 10,
    offset: int = 0,
) -> dict[str, Any]:
    cache_key = consumer_orders_key(consumer_id, limit, offset)
    cached = await consumer_cache_get(cache_key)
    if cached is not None:
        return cached

    count_result = await db.execute(
        select(func.count()).select_from(Orders).where(Orders.consumer_id == consumer_id)
    )
    total = int(count_result.scalar_one())

    result = await db.execute(
        _order_load_query()
        .where(Orders.consumer_id == consumer_id)
        .order_by(Orders.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    orders = result.scalars().unique().all()

    response = {
        "total": total,
        "items": [serialize_consumer_order(order) for order in orders],
    }
    await consumer_cache_set(cache_key, response, ttl_seconds=settings.CONSUMER_CACHE_ORDERS_TTL)
    return response


async def get_consumer_order(db: AsyncSession, consumer_id: UUID, order_id: UUID) -> dict[str, Any]:
    cache_key = consumer_order_detail_key(consumer_id, order_id)
    cached = await consumer_cache_get(cache_key)
    if cached is not None:
        return cached

    result = await db.execute(
        _order_load_query().where(Orders.id == order_id, Orders.consumer_id == consumer_id)
    )
    order = result.scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")

    response = serialize_consumer_order(order)
    await consumer_cache_set(cache_key, response, ttl_seconds=settings.CONSUMER_CACHE_ORDERS_TTL)
    return response


async def list_seller_orders(
    db: AsyncSession,
    seller_profile_id: UUID,
    *,
    limit: int = 15,
    offset: int = 0,
    days: int | None = None,
) -> dict[str, Any]:
    effective_days = days if days is not None else settings.SELLER_ORDERS_DEFAULT_DAYS
    cache_key = seller_orders_key(seller_profile_id, limit, offset, effective_days)
    cached = await seller_cache_get(cache_key)
    if cached is not None:
        return cached

    cutoff = datetime.now(UTC) - timedelta(days=effective_days)
    base_filters = (
        OrderItems.seller_profile_id == seller_profile_id,
        Orders.created_at >= cutoff,
        Orders.payment_status == PaymentStatus.paid,
    )

    count_result = await db.execute(
        select(func.count(func.distinct(Orders.id)))
        .select_from(Orders)
        .join(OrderItems, OrderItems.order_id == Orders.id)
        .where(*base_filters)
    )
    total = int(count_result.scalar_one())

    if total == 0:
        response = {"total": 0, "items": []}
        await seller_cache_set(cache_key, response, ttl_seconds=settings.SELLER_CACHE_ORDERS_TTL)
        return response

    order_ids_result = await db.execute(
        select(Orders.id)
        .join(OrderItems, OrderItems.order_id == Orders.id)
        .where(*base_filters)
        .group_by(Orders.id)
        .order_by(func.max(Orders.created_at).desc())
        .offset(offset)
        .limit(limit)
    )
    order_ids = list(order_ids_result.scalars().all())

    result = await db.execute(
        _seller_order_load_query(seller_profile_id)
        .where(Orders.id.in_(order_ids))
        .order_by(Orders.created_at.desc())
    )
    orders = result.scalars().unique().all()

    response = {
        "total": total,
        "items": [serialize_seller_order(order, seller_profile_id) for order in orders],
    }
    await seller_cache_set(cache_key, response, ttl_seconds=settings.SELLER_CACHE_ORDERS_TTL)
    return response


async def get_seller_order(db: AsyncSession, seller_profile_id: UUID, order_id: UUID) -> dict[str, Any]:
    cache_key = seller_order_detail_key(seller_profile_id, order_id)
    cached = await seller_cache_get(cache_key)
    if cached is not None:
        return cached

    result = await db.execute(
        _seller_order_load_query(seller_profile_id)
        .join(OrderItems, OrderItems.order_id == Orders.id)
        .where(
            Orders.id == order_id,
            OrderItems.seller_profile_id == seller_profile_id,
            Orders.payment_status == PaymentStatus.paid,
        )
    )
    order = result.scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")

    response = serialize_seller_order(order, seller_profile_id)
    await seller_cache_set(cache_key, response, ttl_seconds=settings.SELLER_CACHE_ORDERS_TTL)
    return response


async def mark_as_shipped(
    db: AsyncSession,
    seller_profile_id: UUID,
    order_id: UUID,
) -> dict[str, Any]:
    result = await db.execute(
        _seller_order_load_query(seller_profile_id)
        .join(OrderItems, OrderItems.order_id == Orders.id)
        .where(
            Orders.id == order_id,
            OrderItems.seller_profile_id == seller_profile_id,
        )
    )
    order = result.scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")

    if getattr(order, "payment_status") != PaymentStatus.paid:
        raise HTTPException(status_code=400, detail="Order payment is not completed")

    if getattr(order, "status") != OrderStatus.to_be_shipped:
        raise HTTPException(status_code=400, detail="Order cannot be marked as shipped")

    seller_items = [
        item
        for item in list(getattr(order, "items", []))
        if getattr(item, "seller_profile_id") == seller_profile_id
    ]
    if not seller_items:
        raise HTTPException(status_code=404, detail="Order not found")

    for item in seller_items:
        setattr(item, "status", OrderStatus.shipped)

    sync_order_status(order)
    await db.commit()

    consumer_id = getattr(order, "consumer_id")
    await invalidate_consumer_orders(consumer_id)
    await invalidate_seller_order_writes(seller_profile_id, order_id)

    from app.workers.order_tasks import send_shipped_notification

    send_shipped_notification.delay(str(order_id), str(consumer_id))

    return serialize_seller_order(order, seller_profile_id)
