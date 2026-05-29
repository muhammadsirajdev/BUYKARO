from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.catalog import ProductModerationStatus
from app.models.store import SellerProfileStatus


class CategoryCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class CategoryUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    is_active: bool | None = None


class SellerModerationRequest(BaseModel):
    status: SellerProfileStatus
    moderation_notes: str | None = Field(default=None, max_length=1000)


class ProductModerationRequest(BaseModel):
    moderation_status: ProductModerationStatus
    is_active: bool | None = None


class AdminSellerResponse(BaseModel):
    id: UUID
    user_id: UUID
    store_name: str
    status: SellerProfileStatus
    moderation_notes: str | None
    full_name: str
    email: str
    created_at: datetime
    updated_at: datetime


class AdminCategoryResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AdminProductResponse(BaseModel):
    id: UUID
    title: str
    moderation_status: ProductModerationStatus
    is_active: bool
    quantity: int
    seller_name: str
    category_name: str
    created_at: datetime
    updated_at: datetime


class PlatformAnalyticsResponse(BaseModel):
    total_users: int
    total_sellers: int
    approved_sellers: int
    total_products: int
    active_products: int
    pending_products: int
    total_orders: int
    gross_revenue: Decimal
