import decimal
import enum
import uuid

from sqlalchemy import Column, DateTime, Enum, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import now_utc


class OrderStatus(str, enum.Enum):
    to_be_shipped = "to_be_shipped"
    shipped = "shipped"
    delivered = "delivered"
    cancelled = "cancelled"
    # Legacy values kept for existing rows until migrated
    pending = "pending"
    confirmed = "confirmed"
    processing = "processing"


class PaymentStatus(str, enum.Enum):
    pending = "pending"
    paid = "paid"
    failed = "failed"
    refunded = "refunded"


class Orders(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index("idx_orders_consumer_status", "consumer_id", "status"),
        Index("idx_orders_status_created", "status", "created_at"),
        Index("ix_orders_payment_intent_id", "payment_intent_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    consumer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    delivery_address_id = Column(UUID(as_uuid=True), ForeignKey("delivery_addresses.id", ondelete="SET NULL"), nullable=True)
    order_number = Column(String(32), nullable=False, unique=True, index=True)
    subtotal = Column(Numeric(10, 2), nullable=False, default=decimal.Decimal("0.00"))
    courier_charge = Column(Numeric(10, 2), nullable=False, default=decimal.Decimal("0.00"))
    total_amount = Column(Numeric(12, 2), nullable=False, default=decimal.Decimal("0.00"))
    status = Column(Enum(OrderStatus, name="order_status"), default=OrderStatus.pending, nullable=False, index=True)
    payment_status = Column(Enum(PaymentStatus, name="payment_status"), default=PaymentStatus.pending, nullable=False, index=True)
    payment_intent_id = Column(String(128), nullable=True, index=True)
    stripe_charge_id = Column(String(128), nullable=True)
    checkout_session_id = Column(String(128), nullable=True, unique=True)
    checkout_url = Column(String(500), nullable=True)
    paid_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc, nullable=False)

    consumer = relationship("Users", back_populates="orders")
    delivery_address = relationship("DeliveryAddresses", back_populates="orders")
    items = relationship("OrderItems", back_populates="order", cascade="all, delete-orphan")
    payment_events = relationship("PaymentEvents", back_populates="order")


class OrderItems(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        Index("idx_order_items_seller_status", "seller_profile_id", "status"),
        Index("idx_order_items_order_seller", "order_id", "seller_profile_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id = Column(UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id"), nullable=False, index=True)
    seller_profile_id = Column(UUID(as_uuid=True), ForeignKey("seller_profiles.id"), nullable=False, index=True)
    product_title = Column(String(200), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    unit_price = Column(Numeric(12, 2), nullable=False, default=decimal.Decimal("0.00"))
    total_price = Column(Numeric(12, 2), nullable=False, default=decimal.Decimal("0.00"))
    status = Column(Enum(OrderStatus, name="order_item_status"), default=OrderStatus.pending, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc, nullable=False)

    order = relationship("Orders", back_populates="items")
    product = relationship("Products", back_populates="order_items")
    seller_profile = relationship("SellerProfiles", back_populates="order_items")
