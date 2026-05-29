from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.order import OrderStatus


class CategorySummary(BaseModel):
    id: UUID
    name: str
    slug: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ProductImageResponse(BaseModel):
    id: UUID
    image_url: str
    alt_text: str | None
    sort_order: int
    created_at: datetime


class SellerPublicProfileResponse(BaseModel):
    id: UUID
    store_name: str
    bio: str | None
    status: str
    owner_name: str | None
    owner_username: str | None


class ProductCommentAuthorResponse(BaseModel):
    id: UUID
    full_name: str
    username: str


class ProductCommentReplyResponse(BaseModel):
    id: UUID
    body: str
    author: ProductCommentAuthorResponse
    created_at: datetime
    updated_at: datetime


class ProductCommentResponse(BaseModel):
    id: UUID
    body: str
    author: ProductCommentAuthorResponse
    replies: list[ProductCommentReplyResponse]
    created_at: datetime
    updated_at: datetime


class ProductDetailResponse(BaseModel):
    id: UUID
    title: str
    description: str
    price: Decimal
    quantity: int
    is_active: bool
    is_deleted: bool
    moderation_status: str
    category: CategorySummary
    seller: SellerPublicProfileResponse
    images: list[ProductImageResponse]
    comments: list[ProductCommentResponse]
    comment_count: int
    created_at: datetime
    updated_at: datetime


class ProductQueryResponse(BaseModel):
    total: int
    items: list[dict]


class CreateProductCommentRequest(BaseModel):
    body: str = Field(min_length=2, max_length=1000)


class CreateProductReplyRequest(BaseModel):
    body: str = Field(min_length=2, max_length=1000)


class AddCartItemRequest(BaseModel):
    product_id: UUID
    quantity: int = Field(default=1, ge=1)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(ge=1)


class CartItemResponse(BaseModel):
    product_id: UUID
    title: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal
    available_quantity: int
    image_url: str | None


class CartResponse(BaseModel):
    id: UUID
    consumer_id: UUID
    items: list[CartItemResponse]
    total_items: int
    subtotal: Decimal
    updated_at: datetime


class CheckoutSessionResponse(BaseModel):
    session_id: str
    order_id: UUID
    order_number: str
    checkout_url: str | None
    payment_status: str


class OrderAddressResponse(BaseModel):
    id: UUID
    full_name: str
    phone: str
    address_line_1: str
    address_line_2: str | None
    city: str
    state: str
    postal_code: str
    country: str


class ConsumerOrderItemResponse(BaseModel):
    id: UUID
    product_id: UUID
    product_title: str
    quantity: int
    unit_price: Decimal
    total_price: Decimal
    seller_name: str
    status: OrderStatus


class ConsumerOrderResponse(BaseModel):
    id: UUID
    order_number: str
    status: OrderStatus
    payment_status: str
    subtotal: Decimal
    courier_charge: Decimal
    total_amount: Decimal
    items: list[ConsumerOrderItemResponse]
    address: OrderAddressResponse | None
    paid_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ConsumerOrderQueryResponse(BaseModel):
    total: int
    items: list[ConsumerOrderResponse]
