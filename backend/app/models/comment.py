import uuid

from sqlalchemy import Column, DateTime, ForeignKey, Index, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import now_utc


class ProductComments(Base):
    __tablename__ = "product_comments"
    __table_args__ = (
        Index("idx_comments_product_parent_created", "product_id", "parent_comment_id", "created_at"),
        Index("idx_comments_parent_created", "parent_comment_id", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_comment_id = Column(
        UUID(as_uuid=True),
        ForeignKey("product_comments.id", ondelete="CASCADE"),
        nullable=True,
    )
    body = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc, nullable=False)

    product = relationship("Products", back_populates="comments")
    user = relationship("Users", back_populates="product_comments")
    parent_comment = relationship("ProductComments", remote_side="ProductComments.id", back_populates="replies")
    replies = relationship(
        "ProductComments",
        back_populates="parent_comment",
        cascade="all, delete-orphan",
        order_by="ProductComments.created_at",
    )
