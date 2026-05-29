from __future__ import annotations

import uuid
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.config.stripe import COURIER_CHARGE_PCT
from app.models.cart import CartItems
from app.models.order import OrderItems, Orders, OrderStatus, PaymentStatus
from app.models.store import SellerProfiles
from app.services.address_service import get_user_address_or_404, serialize_address
from app.services.cache_service import (
    invalidate_consumer_cart,
    invalidate_consumer_orders,
    invalidate_consumer_products,
    invalidate_seller_order_writes,
)
from app.services.cart_service import get_or_create_cart
from app.services.stripe_service import PaymentError, create_payment_intent, retrieve_payment_intent


def build_order_number() -> str:
    return f"BK-{uuid.uuid4().hex[:10].upper()}"


def calculate_totals(cart_items: list[Any]) -> tuple[Decimal, Decimal, Decimal]:
    subtotal = Decimal("0.00")
    for cart_item in cart_items:
        line_total = getattr(cart_item, "unit_price") * int(getattr(cart_item, "quantity"))
        subtotal += line_total

    courier_charge = (subtotal * Decimal(str(COURIER_CHARGE_PCT))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total_amount = subtotal + courier_charge
    return subtotal, courier_charge, total_amount


def _build_summary_item(cart_item: Any) -> dict[str, Any]:
    product = getattr(cart_item, "product")
    images = sorted(list(getattr(product, "images", [])), key=lambda image: getattr(image, "sort_order"))
    quantity = int(getattr(cart_item, "quantity"))
    unit_price = getattr(cart_item, "unit_price")
    return {
        "product_id": getattr(product, "id"),
        "title": getattr(product, "title"),
        "quantity": quantity,
        "unit_price": unit_price,
        "line_total": unit_price * quantity,
        "image_url": getattr(images[0], "image_url") if images else None,
    }


async def get_checkout_summary(db: AsyncSession, user_id: UUID, address_id: UUID) -> dict[str, Any]:
    address = await get_user_address_or_404(db, user_id, address_id)
    cart = await get_or_create_cart(db, user_id)
    cart_items = list(getattr(cart, "items", []))
    if not cart_items:
        raise HTTPException(status_code=400, detail="Cart is empty")

    subtotal, courier_charge, total_amount = calculate_totals(cart_items)
    return {
        "items": [_build_summary_item(item) for item in cart_items],
        "subtotal": subtotal,
        "courier_charge_pct": float(COURIER_CHARGE_PCT),
        "courier_charge": courier_charge,
        "total_amount": total_amount,
        "address": serialize_address(address),
    }


async def _validate_cart_items(db: AsyncSession, cart_items: list[Any]) -> None:
    for cart_item in cart_items:
        product = getattr(cart_item, "product", None)
        if product is None:
            raise HTTPException(status_code=400, detail="Cart contains an invalid product")

        requested_quantity = int(getattr(cart_item, "quantity"))
        available_quantity = int(getattr(product, "quantity"))
        if requested_quantity > available_quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Only {available_quantity} units are available for {getattr(product, 'title')}",
            )


async def _create_draft_order(
    db: AsyncSession,
    *,
    consumer_id: UUID,
    address_id: UUID,
    cart_items: list[Any],
    subtotal: Decimal,
    courier_charge: Decimal,
    total_amount: Decimal,
    payment_intent_id: str,
) -> Orders:
    order = Orders(
        consumer_id=consumer_id,
        delivery_address_id=address_id,
        order_number=build_order_number(),
        subtotal=subtotal,
        courier_charge=courier_charge,
        total_amount=total_amount,
        status=OrderStatus.pending,
        payment_status=PaymentStatus.pending,
        payment_intent_id=payment_intent_id,
    )
    db.add(order)
    await db.flush()

    for cart_item in cart_items:
        product = getattr(cart_item, "product")
        requested_quantity = int(getattr(cart_item, "quantity"))
        line_total = getattr(cart_item, "unit_price") * requested_quantity
        db.add(
            OrderItems(
                order_id=getattr(order, "id"),
                product_id=getattr(product, "id"),
                seller_profile_id=getattr(product, "seller_profile_id"),
                product_title=getattr(product, "title"),
                quantity=requested_quantity,
                unit_price=getattr(cart_item, "unit_price"),
                total_price=line_total,
                status=OrderStatus.pending,
            )
        )

    return order


async def create_payment_intent_for_checkout(
    db: AsyncSession,
    user_id: UUID,
    *,
    address_id: UUID,
) -> dict[str, Any]:
    await get_user_address_or_404(db, user_id, address_id)
    cart = await get_or_create_cart(db, user_id)
    cart_items = list(getattr(cart, "items", []))
    if not cart_items:
        raise HTTPException(status_code=400, detail="Cart is empty")

    await _validate_cart_items(db, cart_items)
    subtotal, courier_charge, total_amount = calculate_totals(cart_items)

    order_ref = build_order_number()
    try:
        intent = create_payment_intent(
            float(total_amount),
            metadata={"order_ref": order_ref, "user_id": str(user_id)},
        )
    except PaymentError as exc:
        raise HTTPException(status_code=502, detail=exc.message) from exc

    existing = await db.execute(select(Orders).where(Orders.payment_intent_id == intent.id))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="Payment intent already exists")

    order = await _create_draft_order(
        db,
        consumer_id=user_id,
        address_id=address_id,
        cart_items=cart_items,
        subtotal=subtotal,
        courier_charge=courier_charge,
        total_amount=total_amount,
        payment_intent_id=intent.id,
    )
    setattr(order, "order_number", order_ref)
    await db.commit()

    return {
        "client_secret": intent.client_secret,
        "payment_intent_id": intent.id,
        "order_id": getattr(order, "id"),
        "total_amount": total_amount,
    }


async def _decrement_inventory(db: AsyncSession, order: Orders) -> None:
    for item in list(getattr(order, "items", [])):
        product = getattr(item, "product", None)
        if product is None:
            continue
        available_quantity = int(getattr(product, "quantity"))
        requested_quantity = int(getattr(item, "quantity"))
        setattr(product, "quantity", max(0, available_quantity - requested_quantity))
        if int(getattr(product, "quantity")) <= 0:
            setattr(product, "quantity", 0)
            setattr(product, "is_active", False)


async def _clear_consumer_cart(db: AsyncSession, consumer_id: UUID) -> None:
    cart = await get_or_create_cart(db, consumer_id)
    await db.execute(delete(CartItems).where(CartItems.cart_id == getattr(cart, "id")))
    cart.items.clear()


async def _invalidate_sellers_for_order(order: Orders) -> None:
    seller_ids = {
        getattr(item, "seller_profile_id")
        for item in list(getattr(order, "items", []))
        if getattr(item, "seller_profile_id", None) is not None
    }
    order_id = getattr(order, "id")
    for seller_profile_id in seller_ids:
        await invalidate_seller_order_writes(seller_profile_id, order_id)


async def confirm_order(db: AsyncSession, payment_intent_id: str, *, stripe_charge_id: str | None = None) -> Orders | None:
    result = await db.execute(
        select(Orders)
        .where(Orders.payment_intent_id == payment_intent_id)
        .options(
            selectinload(Orders.items).joinedload(OrderItems.product),
            selectinload(Orders.items).joinedload(OrderItems.seller_profile).joinedload(SellerProfiles.user),
            joinedload(Orders.consumer),
            joinedload(Orders.delivery_address),
        )
    )
    order = result.scalar_one_or_none()
    if order is None:
        return None

    if getattr(order, "payment_status") == PaymentStatus.paid:
        return order

    from datetime import UTC, datetime

    await _decrement_inventory(db, order)
    setattr(order, "payment_status", PaymentStatus.paid)
    setattr(order, "status", OrderStatus.to_be_shipped)
    setattr(order, "paid_at", datetime.now(UTC))
    if stripe_charge_id:
        setattr(order, "stripe_charge_id", stripe_charge_id)

    for item in list(getattr(order, "items", [])):
        setattr(item, "status", OrderStatus.to_be_shipped)

    consumer_id = getattr(order, "consumer_id")
    await _clear_consumer_cart(db, consumer_id)
    await db.commit()

    await invalidate_consumer_cart(consumer_id)
    await invalidate_consumer_orders(consumer_id)
    await invalidate_consumer_products()
    await _invalidate_sellers_for_order(order)

    from app.services.order_notification_service import notify_sellers_new_order

    await notify_sellers_new_order(order)
    return order


def _extract_charge_id(intent: object) -> str | None:
    charges = getattr(intent, "charges", None)
    if charges is None:
        return None
    data = getattr(charges, "data", None) or []
    if not data:
        return None
    return getattr(data[0], "id", None)


async def confirm_checkout_payment(db: AsyncSession, user_id: UUID, order_id: UUID) -> Orders:
    result = await db.execute(
        select(Orders)
        .where(Orders.id == order_id, Orders.consumer_id == user_id)
        .options(selectinload(Orders.items))
    )
    order = result.scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")

    if getattr(order, "payment_status") == PaymentStatus.paid:
        return order

    payment_intent_id = getattr(order, "payment_intent_id", None)
    if not payment_intent_id:
        raise HTTPException(status_code=400, detail="This order has no payment to confirm")

    try:
        intent = retrieve_payment_intent(payment_intent_id)
    except PaymentError as exc:
        raise HTTPException(status_code=502, detail=exc.message) from exc

    status = getattr(intent, "status", None)
    if status == "succeeded":
        confirmed = await confirm_order(
            db,
            payment_intent_id,
            stripe_charge_id=_extract_charge_id(intent),
        )
        if confirmed is None:
            raise HTTPException(status_code=404, detail="Order not found")
        return confirmed

    if status in {"canceled", "requires_payment_method"}:
        await handle_payment_failure(db, payment_intent_id, reason=f"Payment status: {status}")
        raise HTTPException(status_code=402, detail="Payment was not completed")

    raise HTTPException(status_code=409, detail="Payment is still processing. Please wait a moment and refresh.")


async def handle_payment_failure(db: AsyncSession, payment_intent_id: str, *, reason: str | None = None) -> Orders | None:
    result = await db.execute(select(Orders).where(Orders.payment_intent_id == payment_intent_id))
    order = result.scalar_one_or_none()
    if order is None:
        return None

    if getattr(order, "payment_status") == PaymentStatus.paid:
        return order

    setattr(order, "payment_status", PaymentStatus.failed)
    await db.commit()
    await invalidate_consumer_orders(getattr(order, "consumer_id"))
    return order


async def handle_payment_refund(db: AsyncSession, payment_intent_id: str) -> Orders | None:
    result = await db.execute(select(Orders).where(Orders.payment_intent_id == payment_intent_id))
    order = result.scalar_one_or_none()
    if order is None:
        return None

    setattr(order, "payment_status", PaymentStatus.refunded)
    setattr(order, "status", OrderStatus.cancelled)
    for item in list(getattr(order, "items", [])):
        setattr(item, "status", OrderStatus.cancelled)
    await db.commit()
    await invalidate_consumer_orders(getattr(order, "consumer_id"))
    return order
