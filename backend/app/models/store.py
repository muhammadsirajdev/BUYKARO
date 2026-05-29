import enum
import uuid

from sqlalchemy import Boolean, Column, DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import now_utc


class SellerProfileStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class SellerProfiles(Base):
    __tablename__ = "seller_profiles"
    __table_args__ = (
        Index("idx_seller_profiles_status_created", "status", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    store_name = Column(String(150), nullable=False)
    bio = Column(Text, nullable=True)
    status = Column(
        Enum(SellerProfileStatus, name="seller_profile_status"),
        default=SellerProfileStatus.pending,
        nullable=False,
        index=True,
    )
    is_active = Column(Boolean, default=True, nullable=False)
    moderation_notes = Column(Text, nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    rejected_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc, nullable=False)

    user = relationship("Users", back_populates="seller_profile")
    products = relationship("Products", back_populates="seller_profile")
    order_items = relationship("OrderItems", back_populates="seller_profile")
