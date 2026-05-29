import enum
import uuid

from sqlalchemy import Boolean, Column, DateTime, Enum, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import now_utc


class UserRole(str, enum.Enum):
    consumer = "consumer"
    seller = "seller"
    admin = "admin"


class Users(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String, unique=True, nullable=False, index=True)
    username = Column(String, unique=True, nullable=False, index=True)
    full_name = Column(String, nullable=False)
    hashed_password = Column(String, nullable=True)
    role = Column(Enum(UserRole, name="user_role"), default=UserRole.consumer, nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    is_verified = Column(Boolean, default=False, nullable=False)
    auth_provider = Column(String, default="email", nullable=False)
    failed_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc, nullable=False)

    seller_profile = relationship("SellerProfiles", back_populates="user", uselist=False)
    refresh_tokens = relationship("RefreshTokens", back_populates="user", cascade="all, delete-orphan")
    email_verification_tokens = relationship(
        "EmailVerificationTokens",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    password_reset_otps = relationship(
        "PasswordResetOTPs",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    product_comments = relationship("ProductComments", back_populates="user", cascade="all, delete-orphan")
    cart = relationship("Carts", back_populates="consumer", uselist=False)
    orders = relationship("Orders", back_populates="consumer")
    delivery_addresses = relationship(
        "DeliveryAddresses",
        back_populates="user",
        cascade="all, delete-orphan",
    )