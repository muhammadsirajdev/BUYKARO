from __future__ import annotations

import asyncio
from uuid import UUID

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.services.chat_cache import is_user_online
from app.services.redis_service import get_redis
from app.workers.celery_app import celery_app
from app.workers.email_tasks import _send_smtp


def _notification_lock_key(seller_user_id: str, conversation_id: str) -> str:
    return f"buykaro:chat:offline_notify:{seller_user_id}:{conversation_id}"


def schedule_offline_chat_notification(
    seller_user_id: str,
    conversation_id: str,
    customer_name: str,
    product_name: str,
) -> None:
    send_offline_chat_notification.apply_async(
        args=[seller_user_id, conversation_id, customer_name, product_name],
        countdown=300,
    )


@celery_app.task(bind=True, max_retries=2, default_retry_delay=120)
def send_offline_chat_notification(
    self,
    seller_user_id: str,
    conversation_id: str,
    customer_name: str,
    product_name: str,
) -> None:
    async def _should_notify() -> tuple[bool, str | None]:
        if await is_user_online(UUID(seller_user_id)):
            return False, None

        lock_key = _notification_lock_key(seller_user_id, conversation_id)
        redis_conn = await get_redis()
        acquired = await redis_conn.set(lock_key, "1", nx=True, ex=3600)
        if not acquired:
            return False, None

        from app.models.user import Users

        async with AsyncSessionLocal() as db:
            result = await db.execute(select(Users.email).where(Users.id == UUID(seller_user_id)))
            email = result.scalar_one_or_none()
        return True, email

    try:
        should_send, email = asyncio.run(_should_notify())
        if not should_send or not email:
            return

        _send_smtp(
            to_email=email,
            subject="BuyKaro — New chat message",
            html_body=f"""
                <h2>New message about {product_name}</h2>
                <p><strong>{customer_name}</strong> sent you a message while you were away.</p>
                <p>Open your seller dashboard to reply.</p>
            """,
        )
    except Exception as exc:
        raise self.retry(exc=exc) from exc


@celery_app.task
def recalculate_unread_counts() -> None:
    """Hourly consistency pass for unread counters."""

    async def _run() -> None:
        from sqlalchemy import func

        from app.models.chat import ChatConversations, ChatMessages

        async with AsyncSessionLocal() as db:
            result = await db.execute(select(ChatConversations))
            conversations = result.scalars().all()
            from app.models.store import SellerProfiles

            for conv in conversations:
                consumer_unread = await db.scalar(
                    select(func.count())
                    .select_from(ChatMessages)
                    .where(
                        ChatMessages.conversation_id == conv.id,
                        ChatMessages.is_read.is_(False),
                        ChatMessages.deleted_at.is_(None),
                        ChatMessages.sender_id != conv.consumer_id,
                    )
                )
                conv.consumer_unread_count = int(consumer_unread or 0)

                seller = await db.get(SellerProfiles, conv.seller_profile_id)
                if seller:
                    seller_unread = await db.scalar(
                        select(func.count())
                        .select_from(ChatMessages)
                        .where(
                            ChatMessages.conversation_id == conv.id,
                            ChatMessages.is_read.is_(False),
                            ChatMessages.deleted_at.is_(None),
                            ChatMessages.sender_id != seller.user_id,
                        )
                    )
                    conv.seller_unread_count = int(seller_unread or 0)
            await db.commit()

    asyncio.run(_run())
