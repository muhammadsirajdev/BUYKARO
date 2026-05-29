from __future__ import annotations

import asyncio
import html
import re
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.models.catalog import Products
from app.models.chat import ChatConversations, ChatMessages, MessageSenderRole
from app.models.store import SellerProfiles
from app.models.user import Users
from app.services.chat_cache import (
    chat_cache_get,
    chat_cache_set,
    conversation_key,
    conversations_user_key,
    invalidate_after_message,
    invalidate_after_new_conversation,
    invalidate_after_read,
    is_user_online,
    messages_page_key,
    push_undelivered,
    unread_user_key,
)
from app.services.redis_service import get_redis

_TAG_RE = re.compile(r"<[^>]+>")


def sanitize_message_content(content: str) -> str:
    stripped = _TAG_RE.sub("", content).strip()
    return html.unescape(stripped)


async def _check_rate_limit(key: str, limit: int, window_seconds: int) -> None:
    """Incrementing limiter for high-frequency actions (e.g. messages)."""
    redis_conn = await get_redis()
    count = await redis_conn.incr(key)
    if count == 1:
        await redis_conn.expire(key, window_seconds)
    if count > limit:
        raise HTTPException(status_code=429, detail="Rate limit exceeded")


def _conversation_rate_limit_key(user_id: UUID) -> str:
    return f"buykaro:chat:ratelimit:v2:conv:{user_id}"


async def check_message_rate_limit(user_id: UUID) -> None:
    key = f"buykaro:chat:ratelimit:msg:{user_id}"
    await _check_rate_limit(
        key,
        settings.CHAT_RATE_LIMIT_MESSAGES_PER_MIN,
        60,
    )


async def check_conversation_rate_limit(user_id: UUID) -> None:
    """Only counts successful new conversations (see record_new_conversation)."""
    if settings.ENVIRONMENT == "development":
        return
    redis_conn = await get_redis()
    raw = await redis_conn.get(_conversation_rate_limit_key(user_id))
    if raw is not None and int(raw) >= settings.CHAT_RATE_LIMIT_CONVERSATIONS_PER_HOUR:
        raise HTTPException(
            status_code=429,
            detail="Too many new chats started. Try again later.",
        )


async def record_new_conversation(user_id: UUID) -> None:
    if settings.ENVIRONMENT == "development":
        return
    redis_conn = await get_redis()
    key = _conversation_rate_limit_key(user_id)
    count = await redis_conn.incr(key)
    if count == 1:
        await redis_conn.expire(key, 3600)


def _sender_role_for_user(role: str) -> MessageSenderRole:
    if role == "admin":
        return MessageSenderRole.admin
    if role == "seller":
        return MessageSenderRole.seller
    return MessageSenderRole.consumer


async def _get_product_for_chat(db: AsyncSession, product_id: UUID) -> Products:
    result = await db.execute(
        select(Products)
        .options(selectinload(Products.images), selectinload(Products.seller_profile))
        .where(Products.id == product_id, Products.is_deleted.is_(False))
    )
    product = result.scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


async def get_conversation_peer_user_id(
    db: AsyncSession,
    conversation: ChatConversations,
    user_id: UUID,
) -> UUID:
    if conversation.consumer_id == user_id:
        return await _resolve_seller_user_id(db, conversation.seller_profile_id)
    return conversation.consumer_id


async def get_conversation_or_404(db: AsyncSession, conversation_id: UUID) -> ChatConversations:
    result = await db.execute(
        select(ChatConversations).where(ChatConversations.id == conversation_id)
    )
    conversation = result.scalar_one_or_none()
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


async def assert_conversation_access(
    conversation: ChatConversations,
    *,
    user_id: UUID,
    role: str,
    seller_profile_id: UUID | None = None,
) -> str:
    """Returns participant side: consumer | seller | admin."""
    if role == "admin":
        return "admin"

    if conversation.consumer_id == user_id:
        return "consumer"

    if role == "seller" and seller_profile_id and conversation.seller_profile_id == seller_profile_id:
        return "seller"

    raise HTTPException(status_code=403, detail="Not allowed for this conversation")


async def _resolve_seller_user_id(db: AsyncSession, seller_profile_id: UUID) -> UUID:
    result = await db.execute(
        select(SellerProfiles.user_id).where(SellerProfiles.id == seller_profile_id)
    )
    user_id = result.scalar_one_or_none()
    if user_id is None:
        raise HTTPException(status_code=404, detail="Seller not found")
    return user_id


def _conversation_to_dict(
    conversation: ChatConversations,
    *,
    viewer_role: str,
    peer_name: str | None,
    peer_user_id: UUID | None,
) -> dict:
    if viewer_role == "seller":
        unread = conversation.seller_unread_count
        peer_online = conversation.consumer_is_active
    elif viewer_role == "consumer":
        unread = conversation.consumer_unread_count
        peer_online = conversation.seller_is_active
    else:
        unread = conversation.consumer_unread_count + conversation.seller_unread_count
        peer_online = conversation.consumer_is_active or conversation.seller_is_active

    return {
        "id": conversation.id,
        "consumer_id": conversation.consumer_id,
        "seller_profile_id": conversation.seller_profile_id,
        "product_id": conversation.product_id,
        "product_name": conversation.product_name,
        "product_image": conversation.product_image,
        "last_message": conversation.last_message,
        "last_message_at": conversation.last_message_at,
        "consumer_unread_count": conversation.consumer_unread_count,
        "seller_unread_count": conversation.seller_unread_count,
        "consumer_is_active": conversation.consumer_is_active,
        "seller_is_active": conversation.seller_is_active,
        "peer_name": peer_name,
        "peer_online": peer_online,
        "peer_user_id": peer_user_id,
        "unread_count": unread,
        "created_at": conversation.created_at,
        "updated_at": conversation.updated_at,
    }


def _message_to_dict(message: ChatMessages) -> dict:
    role = message.sender_role.value if hasattr(message.sender_role, "value") else str(message.sender_role)
    return {
        "id": message.id,
        "conversation_id": message.conversation_id,
        "sender_id": message.sender_id,
        "sender_role": role,
        "content": message.content,
        "is_read": message.is_read,
        "read_at": message.read_at,
        "created_at": message.created_at,
    }


async def get_or_create_conversation(
    db: AsyncSession,
    *,
    consumer_id: UUID,
    product_id: UUID,
    seller_profile_id: UUID | None = None,
) -> dict:
    product = await _get_product_for_chat(db, product_id)
    resolved_seller_profile_id = seller_profile_id or product.seller_profile_id

    if product.seller_profile_id != resolved_seller_profile_id:
        raise HTTPException(status_code=400, detail="Seller does not own this product")

    result = await db.execute(
        select(ChatConversations).where(
            ChatConversations.consumer_id == consumer_id,
            ChatConversations.seller_profile_id == resolved_seller_profile_id,
            ChatConversations.product_id == product_id,
        )
    )
    existing = result.scalar_one_or_none()
    if existing is not None:
        seller_user_id = await _resolve_seller_user_id(db, existing.seller_profile_id)
        return _conversation_to_dict(
            existing,
            viewer_role="consumer",
            peer_name=product.seller_profile.store_name if product.seller_profile else None,
            peer_user_id=seller_user_id,
        )

    await check_conversation_rate_limit(consumer_id)

    image_url = product.images[0].image_url if product.images else None
    conversation = ChatConversations(
        consumer_id=consumer_id,
        seller_profile_id=resolved_seller_profile_id,
        product_id=product_id,
        product_name=product.title,
        product_image=image_url,
    )
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    await record_new_conversation(consumer_id)

    seller_user_id = await _resolve_seller_user_id(db, conversation.seller_profile_id)
    await invalidate_after_new_conversation(
        consumer_id=consumer_id,
        seller_user_id=seller_user_id,
    )

    return _conversation_to_dict(
        conversation,
        viewer_role="consumer",
        peer_name=product.seller_profile.store_name if product.seller_profile else None,
        peer_user_id=seller_user_id,
    )


async def get_conversation_by_product(
    db: AsyncSession,
    *,
    consumer_id: UUID,
    product_id: UUID,
) -> dict:
    product = await _get_product_for_chat(db, product_id)
    result = await db.execute(
        select(ChatConversations).where(
            ChatConversations.consumer_id == consumer_id,
            ChatConversations.seller_profile_id == product.seller_profile_id,
            ChatConversations.product_id == product_id,
        )
    )
    existing = result.scalar_one_or_none()
    if existing is None:
        raise HTTPException(status_code=404, detail="No conversation for this product yet")

    seller_user_id = await _resolve_seller_user_id(db, existing.seller_profile_id)
    return _conversation_to_dict(
        existing,
        viewer_role="consumer",
        peer_name=product.seller_profile.store_name if product.seller_profile else None,
        peer_user_id=seller_user_id,
    )


async def send_message(
    db: AsyncSession,
    *,
    conversation_id: UUID,
    sender_id: UUID,
    sender_role: str,
    content: str,
    seller_profile_id: UUID | None = None,
) -> tuple[dict, UUID]:
    await check_message_rate_limit(sender_id)
    clean_content = sanitize_message_content(content)
    if not clean_content:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    if len(clean_content) > settings.CHAT_MESSAGE_MAX_LENGTH:
        raise HTTPException(status_code=400, detail="Message too long")

    conversation = await get_conversation_or_404(db, conversation_id)
    participant = await assert_conversation_access(
        conversation,
        user_id=sender_id,
        role=sender_role,
        seller_profile_id=seller_profile_id,
    )

    role_enum = _sender_role_for_user(sender_role)
    now = datetime.now(UTC)
    message = ChatMessages(
        conversation_id=conversation_id,
        sender_id=sender_id,
        sender_role=role_enum,
        content=clean_content,
    )
    db.add(message)

    conversation.last_message = clean_content
    conversation.last_message_at = now
    conversation.updated_at = now

    if participant == "consumer":
        conversation.seller_unread_count += 1
        recipient_user_id = await _resolve_seller_user_id(db, conversation.seller_profile_id)
    elif participant == "seller":
        conversation.consumer_unread_count += 1
        recipient_user_id = conversation.consumer_id
    else:
        recipient_user_id = conversation.consumer_id

    await db.commit()
    await db.refresh(message)
    await db.refresh(conversation)

    seller_user_id = await _resolve_seller_user_id(db, conversation.seller_profile_id)
    await invalidate_after_message(
        conversation_id=conversation_id,
        consumer_id=conversation.consumer_id,
        seller_user_id=seller_user_id,
    )

    payload = {
        "type": "new_message",
        **_message_to_dict(message),
    }

    if not await is_user_online(recipient_user_id):
        await push_undelivered(recipient_user_id, payload)

    if participant == "consumer":
        from app.workers.chat_tasks import schedule_offline_chat_notification

        consumer = await db.get(Users, sender_id)
        schedule_offline_chat_notification(
            str(recipient_user_id),
            str(conversation_id),
            consumer.full_name if consumer else "A customer",
            conversation.product_name,
        )

    return payload, recipient_user_id


async def get_conversations_for_user(
    db: AsyncSession,
    *,
    user_id: UUID,
    role: str,
    seller_profile_id: UUID | None = None,
) -> dict:
    cache_key = conversations_user_key(user_id)
    cached = await chat_cache_get(cache_key)
    if cached is not None:
        return cached

    if role == "seller" and seller_profile_id:
        stmt = (
            select(ChatConversations)
            .where(ChatConversations.seller_profile_id == seller_profile_id)
            .order_by(ChatConversations.last_message_at.desc().nullslast())
        )
        viewer_role = "seller"
    elif role == "consumer":
        stmt = (
            select(ChatConversations)
            .where(ChatConversations.consumer_id == user_id)
            .order_by(ChatConversations.last_message_at.desc().nullslast())
        )
        viewer_role = "consumer"
    else:
        stmt = (
            select(ChatConversations)
            .order_by(ChatConversations.last_message_at.desc().nullslast())
        )
        viewer_role = "admin"

    result = await db.execute(stmt)
    conversations = result.scalars().all()

    consumer_ids = {c.consumer_id for c in conversations}
    seller_profile_ids = {c.seller_profile_id for c in conversations}

    async def load_users() -> dict[UUID, Users]:
        if not consumer_ids:
            return {}
        result = await db.execute(select(Users).where(Users.id.in_(consumer_ids)))
        return {u.id: u for u in result.scalars().all()}

    async def load_sellers() -> dict[UUID, SellerProfiles]:
        if not seller_profile_ids:
            return {}
        result = await db.execute(
            select(SellerProfiles).where(SellerProfiles.id.in_(seller_profile_ids))
        )
        return {s.id: s for s in result.scalars().all()}

    users_by_id, sellers_by_id = await asyncio.gather(load_users(), load_sellers())

    items: list[dict] = []
    for conv in conversations:
        if viewer_role == "consumer":
            seller = sellers_by_id.get(conv.seller_profile_id)
            peer_name = seller.store_name if seller else None
            peer_user_id = seller.user_id if seller else None
        elif viewer_role == "seller":
            consumer = users_by_id.get(conv.consumer_id)
            peer_name = consumer.full_name if consumer else None
            peer_user_id = conv.consumer_id
        else:
            consumer = users_by_id.get(conv.consumer_id)
            seller = sellers_by_id.get(conv.seller_profile_id)
            peer_name = f"{consumer.full_name if consumer else 'User'} · {seller.store_name if seller else 'Store'}"
            peer_user_id = None

        peer_online = await is_user_online(peer_user_id) if peer_user_id else False
        row = _conversation_to_dict(
            conv,
            viewer_role=viewer_role,
            peer_name=peer_name,
            peer_user_id=peer_user_id,
        )
        row["peer_online"] = peer_online
        items.append(row)

    response = {"items": items, "total": len(items)}
    await chat_cache_set(
        cache_key,
        response,
        ttl_seconds=settings.CHAT_CACHE_CONVERSATIONS_TTL,
    )
    return response


async def get_messages(
    db: AsyncSession,
    *,
    conversation_id: UUID,
    user_id: UUID,
    role: str,
    seller_profile_id: UUID | None = None,
    limit: int = 50,
    cursor: str | None = None,
    mark_read: bool = True,
) -> dict:
    conversation = await get_conversation_or_404(db, conversation_id)
    participant = await assert_conversation_access(
        conversation,
        user_id=user_id,
        role=role,
        seller_profile_id=seller_profile_id,
    )

    cache_key = messages_page_key(conversation_id, cursor)
    if not mark_read:
        cached = await chat_cache_get(cache_key)
        if cached is not None:
            return cached

    stmt = (
        select(ChatMessages)
        .where(
            ChatMessages.conversation_id == conversation_id,
            ChatMessages.deleted_at.is_(None),
        )
        .order_by(ChatMessages.created_at.desc())
        .limit(limit + 1)
    )

    if cursor:
        try:
            cursor_dt = datetime.fromisoformat(cursor)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid cursor") from exc
        stmt = stmt.where(ChatMessages.created_at < cursor_dt)

    result = await db.execute(stmt)
    rows = list(result.scalars().all())
    has_more = len(rows) > limit
    if has_more:
        rows = rows[:limit]

    rows.reverse()
    items = [_message_to_dict(m) for m in rows]
    next_cursor = rows[0].created_at.isoformat() if has_more and rows else None

    if mark_read and participant in ("consumer", "seller"):
        await mark_conversation_read(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
            role=role,
            seller_profile_id=seller_profile_id,
        )

    response = {
        "items": items,
        "has_more": has_more,
        "next_cursor": next_cursor,
    }
    await chat_cache_set(cache_key, response, ttl_seconds=settings.CHAT_CACHE_MESSAGES_TTL)
    return response


async def mark_conversation_read(
    db: AsyncSession,
    *,
    conversation_id: UUID,
    user_id: UUID,
    role: str,
    seller_profile_id: UUID | None = None,
) -> dict:
    conversation = await get_conversation_or_404(db, conversation_id)
    participant = await assert_conversation_access(
        conversation,
        user_id=user_id,
        role=role,
        seller_profile_id=seller_profile_id,
    )
    if participant == "admin":
        return {
            "conversation_id": conversation_id,
            "marked_count": 0,
            "consumer_unread_count": conversation.consumer_unread_count,
            "seller_unread_count": conversation.seller_unread_count,
        }

    now = datetime.now(UTC)
    mark_stmt = (
        update(ChatMessages)
        .where(
            ChatMessages.conversation_id == conversation_id,
            ChatMessages.is_read.is_(False),
            ChatMessages.deleted_at.is_(None),
            ChatMessages.sender_id != user_id,
        )
        .values(is_read=True, read_at=now)
    )
    result = await db.execute(mark_stmt)
    marked_count = result.rowcount or 0

    if participant == "consumer":
        conversation.consumer_unread_count = 0
    else:
        conversation.seller_unread_count = 0

    conversation.updated_at = now
    await db.commit()
    await db.refresh(conversation)

    seller_user_id = await _resolve_seller_user_id(db, conversation.seller_profile_id)
    await invalidate_after_read(
        consumer_id=conversation.consumer_id,
        seller_user_id=seller_user_id,
    )

    return {
        "conversation_id": conversation_id,
        "marked_count": marked_count,
        "consumer_unread_count": conversation.consumer_unread_count,
        "seller_unread_count": conversation.seller_unread_count,
    }


async def get_total_unread_count(
    db: AsyncSession,
    *,
    user_id: UUID,
    role: str,
    seller_profile_id: UUID | None = None,
) -> dict:
    cache_key = unread_user_key(user_id)
    cached = await chat_cache_get(cache_key)
    if cached is not None:
        return cached

    if role == "seller" and seller_profile_id:
        stmt = select(func.coalesce(func.sum(ChatConversations.seller_unread_count), 0)).where(
            ChatConversations.seller_profile_id == seller_profile_id
        )
    elif role == "consumer":
        stmt = select(func.coalesce(func.sum(ChatConversations.consumer_unread_count), 0)).where(
            ChatConversations.consumer_id == user_id
        )
    else:
        stmt = select(
            func.coalesce(
                func.sum(
                    ChatConversations.consumer_unread_count + ChatConversations.seller_unread_count
                ),
                0,
            )
        )

    result = await db.execute(stmt)
    total = int(result.scalar_one())
    response = {"total_unread": total}
    await chat_cache_set(cache_key, response, ttl_seconds=settings.CHAT_CACHE_UNREAD_TTL)
    return response


async def soft_delete_message(
    db: AsyncSession,
    *,
    message_id: UUID,
    user_id: UUID,
    role: str,
) -> None:
    result = await db.execute(select(ChatMessages).where(ChatMessages.id == message_id))
    message = result.scalar_one_or_none()
    if message is None:
        raise HTTPException(status_code=404, detail="Message not found")
    if message.sender_id != user_id and role != "admin":
        raise HTTPException(status_code=403, detail="Only the sender can delete this message")
    if message.deleted_at is not None:
        return

    message.deleted_at = datetime.now(UTC)
    await db.commit()


async def update_user_activity(
    db: AsyncSession,
    *,
    conversation_id: UUID,
    user_id: UUID,
    role: str,
    is_active: bool,
    seller_profile_id: UUID | None = None,
) -> None:
    conversation = await get_conversation_or_404(db, conversation_id)
    participant = await assert_conversation_access(
        conversation,
        user_id=user_id,
        role=role,
        seller_profile_id=seller_profile_id,
    )
    if participant == "consumer":
        conversation.consumer_is_active = is_active
    elif participant == "seller":
        conversation.seller_is_active = is_active
    else:
        return

    conversation.updated_at = datetime.now(UTC)
    await db.commit()


async def list_user_conversation_ids(
    db: AsyncSession,
    *,
    user_id: UUID,
    role: str,
    seller_profile_id: UUID | None = None,
) -> list[UUID]:
    if role == "seller" and seller_profile_id:
        stmt = select(ChatConversations.id).where(
            ChatConversations.seller_profile_id == seller_profile_id
        )
    elif role == "consumer":
        stmt = select(ChatConversations.id).where(ChatConversations.consumer_id == user_id)
    elif role == "admin":
        stmt = select(ChatConversations.id)
    else:
        return []
    result = await db.execute(stmt)
    return list(result.scalars().all())
