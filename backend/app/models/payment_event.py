import uuid

from sqlalchemy import Column, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import now_utc


class PaymentEvents(Base):
    __tablename__ = "payment_events"
    __table_args__ = (UniqueConstraint("stripe_event_id", name="uq_payment_events_stripe_event_id"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id = Column(UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    stripe_event_id = Column(String(128), nullable=False)
    event_type = Column(String(128), nullable=False)
    payload = Column(JSONB, nullable=False)
    processed_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)

    order = relationship("Orders", back_populates="payment_events")
