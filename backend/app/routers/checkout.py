from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies.auth import require_consumer
from app.schemas.checkout import (
    AddressCreate,
    AddressResponse,
    AddressUpdate,
    CheckoutSummary,
    CheckoutSummaryRequest,
    ConfirmPaymentRequest,
    ConfirmPaymentResponse,
    CreatePaymentIntentRequest,
    CreatePaymentIntentResponse,
)
from app.services.address_service import (
    delete_address,
    list_addresses,
    save_or_update_address,
    set_default_address,
)
from app.services.checkout_service import (
    confirm_checkout_payment,
    create_payment_intent_for_checkout,
    get_checkout_summary,
)

router = APIRouter(tags=["checkout"])
db_dependency = Annotated[AsyncSession, Depends(get_db)]
consumer_dependency = Annotated[dict[str, str], Depends(require_consumer)]


@router.get("/addresses", response_model=list[AddressResponse])
async def get_addresses(db: db_dependency, user: consumer_dependency) -> list[dict]:
    return await list_addresses(db, UUID(user["user_id"]))


@router.post("/addresses", response_model=AddressResponse, status_code=status.HTTP_201_CREATED)
async def create_address(payload: AddressCreate, db: db_dependency, user: consumer_dependency) -> dict:
    return await save_or_update_address(db, UUID(user["user_id"]), payload)


@router.put("/addresses/{address_id}", response_model=AddressResponse)
async def update_address(
    address_id: UUID,
    payload: AddressUpdate,
    db: db_dependency,
    user: consumer_dependency,
) -> dict:
    return await save_or_update_address(db, UUID(user["user_id"]), payload, address_id=address_id)


@router.delete("/addresses/{address_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_address(address_id: UUID, db: db_dependency, user: consumer_dependency) -> Response:
    await delete_address(db, UUID(user["user_id"]), address_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/addresses/{address_id}/default", response_model=AddressResponse)
async def make_default_address(address_id: UUID, db: db_dependency, user: consumer_dependency) -> dict:
    return await set_default_address(db, UUID(user["user_id"]), address_id)


@router.post("/checkout/summary", response_model=CheckoutSummary)
async def checkout_summary(payload: CheckoutSummaryRequest, db: db_dependency, user: consumer_dependency) -> dict:
    return await get_checkout_summary(db, UUID(user["user_id"]), payload.address_id)


@router.post("/checkout/payment-intent", response_model=CreatePaymentIntentResponse, status_code=status.HTTP_201_CREATED)
async def checkout_payment_intent(
    payload: CreatePaymentIntentRequest,
    db: db_dependency,
    user: consumer_dependency,
) -> dict:
    return await create_payment_intent_for_checkout(
        db,
        UUID(user["user_id"]),
        address_id=payload.address_id,
    )


@router.post("/checkout/confirm-payment", response_model=ConfirmPaymentResponse)
async def checkout_confirm_payment(
    payload: ConfirmPaymentRequest,
    db: db_dependency,
    user: consumer_dependency,
) -> dict:
    order = await confirm_checkout_payment(db, UUID(user["user_id"]), payload.order_id)
    payment_status = getattr(order, "payment_status")
    status_value = getattr(order, "status")
    return {
        "order_id": getattr(order, "id"),
        "payment_status": payment_status.value if hasattr(payment_status, "value") else payment_status,
        "status": status_value.value if hasattr(status_value, "value") else status_value,
    }
