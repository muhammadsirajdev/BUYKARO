import enum
import uuid

from sqlalchemy import Boolean, Column, DateTime, Enum, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import now_utc


class MessageSenderRole(str, enum.Enum):
    consumer = "consumer"
    seller = "seller"
    admin = "admin"


class ChatConversations(Base):
    __tablename__ = "chat_conversations"
    __table_args__ = (
        UniqueConstraint(
            "consumer_id",
            "seller_profile_id",
            "product_id",
            name="uq_chat_conversations_consumer_seller_product",
        ),
        Index("idx_chat_conversations_consumer_updated", "consumer_id", "updated_at"),
        Index("idx_chat_conversations_seller_updated", "seller_profile_id", "updated_at"),
        Index("idx_chat_conversations_product_id", "product_id"),
        Index("idx_chat_conversations_last_message_at", "last_message_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    consumer_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    seller_profile_id = Column(
        UUID(as_uuid=True),
        ForeignKey("seller_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    product_name = Column(String(200), nullable=False)
    product_image = Column(String(500), nullable=True)
    last_message = Column(Text, nullable=True)
    last_message_at = Column(DateTime(timezone=True), nullable=True)
    consumer_unread_count = Column(Integer, default=0, nullable=False)
    seller_unread_count = Column(Integer, default=0, nullable=False)
    consumer_is_active = Column(Boolean, default=False, nullable=False)
    seller_is_active = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc, nullable=False)

    messages = relationship(
        "ChatMessages",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatMessages.created_at",
    )


class ChatMessages(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        Index("idx_chat_messages_conversation_created", "conversation_id", "created_at"),
        Index("idx_chat_messages_sender_id", "sender_id"),
        Index("idx_chat_messages_created_at", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(
        UUID(as_uuid=True),
        ForeignKey("chat_conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    sender_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    sender_role = Column(Enum(MessageSenderRole, name="message_sender_role"), nullable=False)
    content = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)
    read_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    conversation = relationship("ChatConversations", back_populates="messages")
