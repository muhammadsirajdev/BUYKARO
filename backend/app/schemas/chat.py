from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class CreateConversationRequest(BaseModel):
    product_id: UUID
    seller_profile_id: UUID | None = None


class MessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    sender_id: UUID
    sender_role: str
    content: str
    is_read: bool
    read_at: datetime | None
    created_at: datetime


class ConversationResponse(BaseModel):
    id: UUID
    consumer_id: UUID
    seller_profile_id: UUID
    product_id: UUID
    product_name: str
    product_image: str | None
    last_message: str | None
    last_message_at: datetime | None
    consumer_unread_count: int
    seller_unread_count: int
    consumer_is_active: bool
    seller_is_active: bool
    peer_name: str | None = None
    peer_online: bool = False
    unread_count: int = 0
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    items: list[ConversationResponse]
    total: int


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class MessageListResponse(BaseModel):
    items: list[MessageResponse]
    has_more: bool
    next_cursor: str | None = None


class UnreadCountResponse(BaseModel):
    total_unread: int


class MarkReadResponse(BaseModel):
    conversation_id: UUID
    marked_count: int
    consumer_unread_count: int
    seller_unread_count: int
