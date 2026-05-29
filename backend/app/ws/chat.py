from __future__ import annotations

import asyncio
import json
import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.store import SellerProfiles
from app.services.auth_service import decode_access_token
from app.services.cache_service import dumps_cache
from app.services.chat_cache import flush_undelivered, set_user_online, ws_room
from app.services.chat_service import (
    get_conversation_or_404,
    get_conversation_peer_user_id,
    get_messages,
    list_user_conversation_ids,
    mark_conversation_read,
    send_message,
    update_user_activity,
)
from app.services.redis_service import is_access_token_blacklisted
from app.ws.connection_manager import connection_manager
from app.ws.delivery import deliver_chat_event
from app.ws.redis_pubsub import chat_pubsub

logger = logging.getLogger(__name__)

router = APIRouter()


async def _authenticate_ws(token: str) -> dict[str, str]:
    payload = decode_access_token(token)
    if await is_access_token_blacklisted(token):
        raise ValueError("Token revoked")
    user_id = payload.get("sub")
    role = payload.get("role")
    if not isinstance(user_id, str) or not isinstance(role, str):
        raise ValueError("Invalid token payload")
    return {"user_id": user_id, "role": role}


async def _seller_profile_id_for_user(db: AsyncSession, user_id: UUID) -> UUID | None:
    result = await db.execute(select(SellerProfiles.id).where(SellerProfiles.user_id == user_id))
    return result.scalar_one_or_none()


async def _subscribe_user_conversations(
    db: AsyncSession,
    *,
    user_id: UUID,
    role: str,
    seller_profile_id: UUID | None,
    websocket: WebSocket,
) -> list[UUID]:
    conversation_ids = await list_user_conversation_ids(
        db,
        user_id=user_id,
        role=role,
        seller_profile_id=seller_profile_id,
    )
    await asyncio.gather(
        *[
            _join_conversation(websocket, conversation_id)
            for conversation_id in conversation_ids
        ]
    )
    return conversation_ids


async def _join_conversation(websocket: WebSocket, conversation_id: UUID) -> None:
    room = ws_room(conversation_id)
    await connection_manager.connect(websocket, room)
    await chat_pubsub.subscribe_conversation(str(conversation_id))


async def _leave_conversation(websocket: WebSocket, conversation_id: UUID) -> None:
    room = ws_room(conversation_id)
    await connection_manager.disconnect(websocket, room)
    if connection_manager.room_member_count(room) == 0:
        await chat_pubsub.unsubscribe_conversation(str(conversation_id))


async def _resync_subscriptions(
    db: AsyncSession,
    *,
    user_id: UUID,
    role: str,
    seller_profile_id: UUID | None,
    websocket: WebSocket,
    joined_ids: list[UUID],
) -> None:
    """Join any conversations created after the initial WebSocket connect."""
    current_ids = await list_user_conversation_ids(
        db,
        user_id=user_id,
        role=role,
        seller_profile_id=seller_profile_id,
    )
    for conv_id in current_ids:
        if conv_id in joined_ids:
            continue
        await _join_conversation(websocket, conv_id)
        joined_ids.append(conv_id)


@router.websocket("/ws/chat")
async def chat_websocket(
    websocket: WebSocket,
    token: Annotated[str, Query()],
) -> None:
    try:
        session = await _authenticate_ws(token)
    except Exception:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    user_id = UUID(session["user_id"])
    role = session["role"]

    await connection_manager.register_user(websocket, str(user_id))
    await chat_pubsub.subscribe_user(str(user_id))

    ping_task: asyncio.Task | None = None
    joined_ids: list[UUID] = []

    async with AsyncSessionLocal() as db:
        seller_profile_id = None
        if role == "seller":
            seller_profile_id = await _seller_profile_id_for_user(db, user_id)

        joined_ids = await _subscribe_user_conversations(
            db,
            user_id=user_id,
            role=role,
            seller_profile_id=seller_profile_id,
            websocket=websocket,
        )

        await set_user_online(user_id)
        pending = await flush_undelivered(user_id)
        for payload in pending:
            await websocket.send_text(json.dumps(payload))

    async def ping_loop() -> None:
        while True:
            await asyncio.sleep(settings.CHAT_WS_PING_INTERVAL)
            try:
                await websocket.send_json({"type": "ping"})
                await set_user_online(user_id)
                async with AsyncSessionLocal() as db:
                    seller_profile_id = None
                    if role == "seller":
                        seller_profile_id = await _seller_profile_id_for_user(db, user_id)
                    await _resync_subscriptions(
                        db,
                        user_id=user_id,
                        role=role,
                        seller_profile_id=seller_profile_id,
                        websocket=websocket,
                        joined_ids=joined_ids,
                    )
            except Exception:
                break

    ping_task = asyncio.create_task(ping_loop())

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "detail": "Invalid JSON"})
                continue

            msg_type = data.get("type")
            if msg_type == "pong":
                await set_user_online(user_id)
                continue

            async with AsyncSessionLocal() as db:
                seller_profile_id = None
                if role == "seller":
                    seller_profile_id = await _seller_profile_id_for_user(db, user_id)

                if msg_type == "join":
                    conv_id = UUID(str(data["conversation_id"]))
                    await _join_conversation(websocket, conv_id)
                    if conv_id not in joined_ids:
                        joined_ids.append(conv_id)
                    await websocket.send_json({"type": "joined", "conversation_id": str(conv_id)})
                    continue

                if msg_type == "leave":
                    conv_id = UUID(str(data["conversation_id"]))
                    await _leave_conversation(websocket, conv_id)
                    joined_ids = [cid for cid in joined_ids if cid != conv_id]
                    await websocket.send_json({"type": "left", "conversation_id": str(conv_id)})
                    continue

                if msg_type == "send_message":
                    conv_id = UUID(str(data["conversation_id"]))
                    content = str(data.get("content", ""))
                    payload, recipient_user_id = await send_message(
                        db,
                        conversation_id=conv_id,
                        sender_id=user_id,
                        sender_role=role,
                        content=content,
                        seller_profile_id=seller_profile_id,
                    )
                    await deliver_chat_event(
                        conv_id,
                        payload,
                        recipient_user_id=recipient_user_id,
                    )
                    await websocket.send_text(dumps_cache({"type": "ack", "message": payload}))
                    continue

                if msg_type in ("typing", "stopped_typing"):
                    conv_id = UUID(str(data["conversation_id"]))
                    event = {
                        "type": msg_type,
                        "conversation_id": str(conv_id),
                        "user_id": str(user_id),
                        "role": role,
                    }
                    await deliver_chat_event(conv_id, event)
                    continue

                if msg_type == "read":
                    conv_id = UUID(str(data["conversation_id"]))
                    result = await mark_conversation_read(
                        db,
                        conversation_id=conv_id,
                        user_id=user_id,
                        role=role,
                        seller_profile_id=seller_profile_id,
                    )
                    conversation = await get_conversation_or_404(db, conv_id)
                    peer_user_id = await get_conversation_peer_user_id(db, conversation, user_id)
                    receipt = {
                        "type": "read_receipt",
                        "conversation_id": str(conv_id),
                        "reader_id": str(user_id),
                        **result,
                    }
                    await deliver_chat_event(conv_id, receipt, recipient_user_id=peer_user_id)
                    continue

                if msg_type == "fetch_messages":
                    conv_id = UUID(str(data["conversation_id"]))
                    cursor = data.get("cursor")
                    response = await get_messages(
                        db,
                        conversation_id=conv_id,
                        user_id=user_id,
                        role=role,
                        seller_profile_id=seller_profile_id,
                        cursor=cursor,
                        mark_read=bool(data.get("mark_read", True)),
                    )
                    await websocket.send_json({"type": "messages", **response})
                    continue

                if msg_type in ("active", "inactive"):
                    conv_id = UUID(str(data["conversation_id"]))
                    await update_user_activity(
                        db,
                        conversation_id=conv_id,
                        user_id=user_id,
                        role=role,
                        is_active=msg_type == "active",
                        seller_profile_id=seller_profile_id,
                    )
                    continue

                await websocket.send_json({"type": "error", "detail": "Unknown message type"})

    except WebSocketDisconnect:
        pass
    finally:
        if ping_task:
            ping_task.cancel()
        for conv_id in joined_ids:
            await _leave_conversation(websocket, conv_id)
        await chat_pubsub.unsubscribe_user(str(user_id))
        await connection_manager.unregister_user(websocket)
        await connection_manager.disconnect(websocket)
