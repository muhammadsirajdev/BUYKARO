from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.order import Orders
from app.models.payment_event import PaymentEvents
from app.services.checkout_service import confirm_order, handle_payment_failure, handle_payment_refund
from app.services.stripe_service import PaymentError, verify_webhook

logger = logging.getLogger(__name__)


async def _record_payment_event(
    db: AsyncSession,
    *,
    stripe_event_id: str,
    event_type: str,
    payload: dict[str, Any],
    order_id: UUID | None = None,
) -> bool:
    existing = await db.execute(
        select(PaymentEvents.id).where(PaymentEvents.stripe_event_id == stripe_event_id)
    )
    if existing.scalar_one_or_none() is not None:
        return False

    db.add(
        PaymentEvents(
            order_id=order_id,
            stripe_event_id=stripe_event_id,
            event_type=event_type,
            payload=payload,
            processed_at=datetime.now(UTC),
        )
    )
    await db.commit()
    return True


async def process_stripe_webhook(db: AsyncSession, payload: bytes, sig_header: str) -> None:
    try:
        event = verify_webhook(payload, sig_header)
    except PaymentError as exc:
        raise ValueError(exc.message) from exc

    stripe_event_id = str(event.get("id", ""))
    event_type = str(event.get("type", ""))
    data_object = dict((event.get("data") or {}).get("object") or {})

    payment_intent_id = data_object.get("id") if event_type.startswith("payment_intent.") else data_object.get("payment_intent")
    order_id: UUID | None = None

    if payment_intent_id:
        order_result = await db.execute(select(Orders.id).where(Orders.payment_intent_id == payment_intent_id))
        found_order_id = order_result.scalar_one_or_none()
        if found_order_id is not None:
            order_id = found_order_id

    is_new = await _record_payment_event(
        db,
        stripe_event_id=stripe_event_id,
        event_type=event_type,
        payload=event,
        order_id=order_id,
    )
    if not is_new:
        return

    if event_type == "payment_intent.succeeded":
        charge_id = None
        charges = data_object.get("charges", {})
        charge_data = (charges.get("data") or [{}])[0] if isinstance(charges, dict) else {}
        if isinstance(charge_data, dict):
            charge_id = charge_data.get("id")
        await confirm_order(db, str(payment_intent_id), stripe_charge_id=charge_id)
    elif event_type == "payment_intent.payment_failed":
        failure_message = None
        last_error = data_object.get("last_payment_error")
        if isinstance(last_error, dict):
            failure_message = last_error.get("message")
        await handle_payment_failure(db, str(payment_intent_id), reason=failure_message)
    elif event_type == "payment_intent.canceled":
        await handle_payment_failure(db, str(payment_intent_id), reason="Payment canceled")
    elif event_type == "charge.refunded":
        refund_payment_intent = data_object.get("payment_intent")
        if refund_payment_intent:
            await handle_payment_refund(db, str(refund_payment_intent))
