from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.order import OrderStatus
from app.models.store import SellerProfileStatus


class SellerProductCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10)
    price: Decimal = Field(gt=0)
    quantity: int = Field(ge=0)
    category_id: UUID


class SellerProductUpdateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10)
    price: Decimal = Field(gt=0)
    quantity: int = Field(ge=0)
    category_id: UUID


class ProductImageCreateRequest(BaseModel):
    image_url: str = Field(min_length=5, max_length=500)
    alt_text: str | None = Field(default=None, max_length=255)
    sort_order: int = Field(default=0, ge=0)


class ProductImageResponse(BaseModel):
    id: UUID
    image_url: str
    alt_text: str | None
    sort_order: int
    created_at: datetime


class SellerProfileSummary(BaseModel):
    id: UUID
    store_name: str
    status: SellerProfileStatus


class CategorySummary(BaseModel):
    id: UUID
    name: str
    slug: str
    is_active: bool


class SellerProductResponse(BaseModel):
    id: UUID
    title: str
    description: str
    price: Decimal
    quantity: int
    is_active: bool
    is_deleted: bool
    moderation_status: str
    category: CategorySummary
    seller: SellerProfileSummary
    images: list[ProductImageResponse]
    created_at: datetime
    updated_at: datetime


class SellerOrderItemResponse(BaseModel):
    id: UUID
    product_id: UUID
    product_title: str
    quantity: int
    unit_price: Decimal
    total_price: Decimal
    status: OrderStatus


class SellerOrderResponse(BaseModel):
    id: UUID
    order_number: str
    consumer_id: UUID
    consumer_name: str
    status: OrderStatus
    payment_status: str
    subtotal: Decimal
    courier_charge: Decimal
    total_amount: Decimal
    items: list[SellerOrderItemResponse]
    address: dict | None = None
    paid_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class SellerOrderCounts(BaseModel):
    to_be_shipped: int
    shipped: int
    delivered: int


class SellerDashboardResponse(BaseModel):
    total_products: int
    active_products: int
    order_counts: SellerOrderCounts
    total_revenue: Decimal
    recent_orders: list[SellerOrderResponse]
    low_stock_products: list[SellerProductResponse]


class PaginatedSellerProductsResponse(BaseModel):
    total: int
    items: list[SellerProductResponse]


class PaginatedSellerOrdersResponse(BaseModel):
    total: int
    items: list[SellerOrderResponse]


class SellerBootstrapResponse(BaseModel):
    dashboard: SellerDashboardResponse
    products: PaginatedSellerProductsResponse
    categories: list[CategorySummary]
