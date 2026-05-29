from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.order import Orders
from app.models.user import Users
from app.workers.celery_app import celery_app
from app.workers.email_tasks import _send_smtp
from app.ws.connection_manager import connection_manager

logger = logging.getLogger(__name__)


async def _fetch_seller_email(seller_user_id: str) -> str | None:
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Users.email).where(Users.id == seller_user_id))
        return result.scalar_one_or_none()



@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def send_new_order_email(self, seller_user_id: str, payload: dict[str, Any]) -> None:
    if connection_manager.is_user_connected(seller_user_id):
        return

    try:
        import asyncio

        email = asyncio.run(_fetch_seller_email(seller_user_id))
        if not email:
            return

        _send_smtp(
            to_email=email,
            subject="BuyKaro — New paid order",
            html_body=f"""
                <h2>New order received</h2>
                <p><strong>{payload.get('customer_name', 'A customer')}</strong> placed a new order.</p>
                <p>Product: {payload.get('product_name', 'Product')}</p>
                <p>Total: PKR {payload.get('total', '0')}</p>
                <p><a href="{settings.FRONTEND_URL}/seller/orders">View in dashboard</a></p>
            """,
        )
    except Exception as exc:
        logger.exception("Failed to send new order email")
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def send_shipped_notification(self, order_id: str, consumer_id: str) -> None:
    try:
        import asyncio

        async def _notify() -> None:
            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    select(Orders, Users.email, Users.full_name)
                    .join(Users, Users.id == Orders.consumer_id)
                    .where(Orders.id == order_id, Orders.consumer_id == consumer_id)
                )
                row = result.one_or_none()
                if row is None:
                    return
                order, email, full_name = row

                await connection_manager.send_to_user(
                    consumer_id,
                    {
                        "type": "order_shipped",
                        "order_id": order_id,
                        "order_number": getattr(order, "order_number"),
                    },
                )

                if email:
                    _send_smtp(
                        to_email=email,
                        subject="BuyKaro — Your order has shipped",
                        html_body=f"""
                            <h2>Hi {full_name},</h2>
                            <p>Your order <strong>{getattr(order, 'order_number')}</strong> has been shipped.</p>
                            <p><a href="{settings.FRONTEND_URL}/app/orders/{order_id}">Track your order</a></p>
                        """,
                    )

        asyncio.run(_notify())
    except Exception as exc:
        logger.exception("Failed to send shipped notification")
        raise self.retry(exc=exc)
