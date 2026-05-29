import decimal
import enum
import uuid

from sqlalchemy import Boolean, Column, DateTime, Enum, ForeignKey, Index, Integer, Numeric, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import now_utc


class ProductModerationStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    hidden = "hidden"
    rejected = "rejected"


class Categories(Base):
    __tablename__ = "categories"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False, unique=True)
    slug = Column(String(120), nullable=False, unique=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc, nullable=False)

    products = relationship("Products", back_populates="category")


class Products(Base):
    __tablename__ = "products"
    __table_args__ = (
        Index("idx_products_category_active_deleted_created",
              "category_id", "is_active", "is_deleted", "created_at"),
        Index("idx_products_seller_active_deleted",
              "seller_profile_id", "is_active", "is_deleted"),
        Index("idx_products_moderation_deleted",
              "moderation_status", "is_deleted"),
        Index("idx_products_category_active_price",
              "category_id", "is_active", "is_deleted", "price"),
        Index("idx_products_listing",
              "is_deleted", "is_active", "moderation_status",
              text("created_at DESC")),
        Index("idx_products_quantity",
              "quantity",
              postgresql_where=text("is_deleted = false")),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    seller_profile_id = Column(
        UUID(as_uuid=True),
        ForeignKey("seller_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category_id = Column(UUID(as_uuid=True), ForeignKey("categories.id"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    price = Column(Numeric(12, 2), nullable=False, default=decimal.Decimal("0.00"))
    quantity = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, default=True, nullable=False)
    is_deleted = Column(Boolean, default=False, nullable=False)
    moderation_status = Column(
        Enum(ProductModerationStatus, name="product_moderation_status"),
        default=ProductModerationStatus.pending,
        nullable=False,
    )
    created_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc, nullable=False)

    seller_profile = relationship("SellerProfiles", back_populates="products")
    category = relationship("Categories", back_populates="products")
    images = relationship(
        "ProductImages",
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductImages.sort_order",
    )
    comments = relationship("ProductComments", back_populates="product", cascade="all, delete-orphan")
    cart_items = relationship("CartItems", back_populates="product")
    order_items = relationship("OrderItems", back_populates="product")


class ProductImages(Base):
    __tablename__ = "product_images"
    __table_args__ = (
        Index("idx_product_images_product_sort", "product_id", "sort_order"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    image_url = Column(String(500), nullable=False)
    alt_text = Column(String(255), nullable=True)
    sort_order = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)

    product = relationship("Products", back_populates="images")
