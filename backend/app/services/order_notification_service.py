from __future__ import annotations

from typing import Any

from app.models.order import OrderItems, Orders
from app.ws.connection_manager import connection_manager


async def notify_sellers_new_order(order: Orders) -> None:
    consumer = getattr(order, "consumer")
    consumer_name = getattr(consumer, "full_name", "Customer")
    notified: set[str] = set()

    for item in list(getattr(order, "items", [])):
        seller_profile = getattr(item, "seller_profile", None)
        seller_user = getattr(seller_profile, "user", None) if seller_profile else None
        if seller_user is None:
            continue

        seller_user_id = str(getattr(seller_user, "id"))
        if seller_user_id in notified:
            continue
        notified.add(seller_user_id)

        payload: dict[str, Any] = {
            "type": "new_order",
            "order_id": str(getattr(order, "id")),
            "customer_name": consumer_name,
            "product_name": getattr(item, "product_title", "Product"),
            "total": str(getattr(order, "total_amount")),
        }
        await connection_manager.send_to_user(seller_user_id, payload)

        from app.workers.order_tasks import send_new_order_email

        send_new_order_email.apply_async(
            args=[seller_user_id, payload],
            countdown=300,
        )
