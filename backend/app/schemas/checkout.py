from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class AddressCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    phone: str = Field(min_length=7, max_length=32)
    address_line_1: str = Field(min_length=3, max_length=300)
    address_line_2: str | None = Field(default=None, max_length=300)
    city: str = Field(min_length=2, max_length=120)
    state: str = Field(min_length=2, max_length=120)
    postal_code: str = Field(min_length=3, max_length=20)
    country: str = Field(default="PK", min_length=2, max_length=2)
    is_default: bool = False


class AddressUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    phone: str = Field(min_length=7, max_length=32)
    address_line_1: str = Field(min_length=3, max_length=300)
    address_line_2: str | None = Field(default=None, max_length=300)
    city: str = Field(min_length=2, max_length=120)
    state: str = Field(min_length=2, max_length=120)
    postal_code: str = Field(min_length=3, max_length=20)
    country: str = Field(default="PK", min_length=2, max_length=2)
    is_default: bool = False


class AddressResponse(BaseModel):
    id: UUID
    full_name: str
    phone: str
    address_line_1: str
    address_line_2: str | None
    city: str
    state: str
    postal_code: str
    country: str
    is_default: bool
    created_at: datetime
    updated_at: datetime


class CheckoutSummaryItem(BaseModel):
    product_id: UUID
    title: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal
    image_url: str | None


class CheckoutSummaryRequest(BaseModel):
    address_id: UUID


class CheckoutSummary(BaseModel):
    items: list[CheckoutSummaryItem]
    subtotal: Decimal
    courier_charge_pct: float
    courier_charge: Decimal
    total_amount: Decimal
    address: AddressResponse


class CreatePaymentIntentRequest(BaseModel):
    address_id: UUID


class CreatePaymentIntentResponse(BaseModel):
    client_secret: str
    payment_intent_id: str
    order_id: UUID
    total_amount: Decimal


class ConfirmPaymentRequest(BaseModel):
    order_id: UUID


class ConfirmPaymentResponse(BaseModel):
    order_id: UUID
    payment_status: str
    status: str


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


class CheckoutOrderItemResponse(BaseModel):
    id: UUID
    product_id: UUID
    product_title: str
    quantity: int
    unit_price: Decimal
    total_price: Decimal
    seller_name: str
    status: str


class CheckoutOrderResponse(BaseModel):
    id: UUID
    order_number: str
    status: str
    payment_status: str
    subtotal: Decimal
    courier_charge: Decimal
    total_amount: Decimal
    items: list[CheckoutOrderItemResponse]
    address: OrderAddressResponse | None
    paid_at: datetime | None
    created_at: datetime
    updated_at: datetime
