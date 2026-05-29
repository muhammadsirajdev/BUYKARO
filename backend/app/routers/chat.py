from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies.auth import get_current_user
from app.models.store import SellerProfiles
from app.schemas.chat import (
    ConversationListResponse,
    ConversationResponse,
    CreateConversationRequest,
    MarkReadResponse,
    MessageListResponse,
    MessageResponse,
    SendMessageRequest,
    UnreadCountResponse,
)
from app.services.chat_service import (
    get_conversation_or_404,
    get_conversation_peer_user_id,
    get_conversation_by_product,
    get_conversations_for_user,
    get_messages,
    get_or_create_conversation,
    get_total_unread_count,
    mark_conversation_read,
    send_message,
    soft_delete_message,
)
from app.ws.delivery import deliver_chat_event

router = APIRouter(prefix="/chat", tags=["chat"])
db_dependency = Annotated[AsyncSession, Depends(get_db)]
user_dependency = Annotated[dict[str, str], Depends(get_current_user)]


async def _seller_profile_id(db: AsyncSession, user: dict[str, str]) -> UUID | None:
    if user["role"] not in ("seller", "admin"):
        return None
    result = await db.execute(
        select(SellerProfiles.id).where(SellerProfiles.user_id == UUID(user["user_id"]))
    )
    return result.scalar_one_or_none()


@router.get("/conversations", response_model=ConversationListResponse)
async def list_conversations(db: db_dependency, user: user_dependency) -> dict:
    seller_profile_id = await _seller_profile_id(db, user)
    return await get_conversations_for_user(
        db,
        user_id=UUID(user["user_id"]),
        role=user["role"],
        seller_profile_id=seller_profile_id,
    )


@router.get("/conversations/by-product/{product_id}", response_model=ConversationResponse)
async def conversation_for_product(
    product_id: UUID,
    db: db_dependency,
    user: user_dependency,
) -> dict:
    if user["role"] not in ("consumer", "admin"):
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Only consumers can open product chats")
    return await get_conversation_by_product(
        db,
        consumer_id=UUID(user["user_id"]),
        product_id=product_id,
    )


@router.post("/conversations", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: CreateConversationRequest,
    db: db_dependency,
    user: user_dependency,
) -> dict:
    if user["role"] not in ("consumer", "admin"):
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Only consumers can start product chats")
    return await get_or_create_conversation(
        db,
        consumer_id=UUID(user["user_id"]),
        product_id=payload.product_id,
        seller_profile_id=payload.seller_profile_id,
    )


@router.get("/conversations/{conversation_id}/messages", response_model=MessageListResponse)
async def list_messages(
    conversation_id: UUID,
    db: db_dependency,
    user: user_dependency,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = None,
    mark_read: bool = True,
) -> dict:
    seller_profile_id = await _seller_profile_id(db, user)
    return await get_messages(
        db,
        conversation_id=conversation_id,
        user_id=UUID(user["user_id"]),
        role=user["role"],
        seller_profile_id=seller_profile_id,
        limit=limit,
        cursor=cursor,
        mark_read=mark_read,
    )


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_message(
    conversation_id: UUID,
    payload: SendMessageRequest,
    db: db_dependency,
    user: user_dependency,
) -> dict:
    seller_profile_id = await _seller_profile_id(db, user)
    result, recipient_user_id = await send_message(
        db,
        conversation_id=conversation_id,
        sender_id=UUID(user["user_id"]),
        sender_role=user["role"],
        content=payload.content,
        seller_profile_id=seller_profile_id,
    )
    await deliver_chat_event(conversation_id, result, recipient_user_id=recipient_user_id)
    return result


@router.put("/conversations/{conversation_id}/read", response_model=MarkReadResponse)
async def mark_read(
    conversation_id: UUID,
    db: db_dependency,
    user: user_dependency,
) -> dict:
    seller_profile_id = await _seller_profile_id(db, user)
    user_id = UUID(user["user_id"])
    result = await mark_conversation_read(
        db,
        conversation_id=conversation_id,
        user_id=user_id,
        role=user["role"],
        seller_profile_id=seller_profile_id,
    )
    conversation = await get_conversation_or_404(db, conversation_id)
    peer_user_id = await get_conversation_peer_user_id(db, conversation, user_id)
    receipt = {
        "type": "read_receipt",
        "conversation_id": str(conversation_id),
        "reader_id": user["user_id"],
        **result,
    }
    await deliver_chat_event(conversation_id, receipt, recipient_user_id=peer_user_id)
    return result


@router.get("/unread-count", response_model=UnreadCountResponse)
async def unread_count(db: db_dependency, user: user_dependency) -> dict:
    seller_profile_id = await _seller_profile_id(db, user)
    return await get_total_unread_count(
        db,
        user_id=UUID(user["user_id"]),
        role=user["role"],
        seller_profile_id=seller_profile_id,
    )


@router.delete("/messages/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_message(
    message_id: UUID,
    db: db_dependency,
    user: user_dependency,
) -> None:
    await soft_delete_message(
        db,
        message_id=message_id,
        user_id=UUID(user["user_id"]),
        role=user["role"],
    )
