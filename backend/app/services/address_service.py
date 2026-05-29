from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.delivery_address import DeliveryAddresses
from app.schemas.checkout import AddressCreate, AddressUpdate


def serialize_address(address: DeliveryAddresses) -> dict[str, Any]:
    return {
        "id": getattr(address, "id"),
        "full_name": getattr(address, "full_name"),
        "phone": getattr(address, "phone"),
        "address_line_1": getattr(address, "address_line_1"),
        "address_line_2": getattr(address, "address_line_2"),
        "city": getattr(address, "city"),
        "state": getattr(address, "state"),
        "postal_code": getattr(address, "postal_code"),
        "country": getattr(address, "country"),
        "is_default": bool(getattr(address, "is_default")),
        "created_at": getattr(address, "created_at"),
        "updated_at": getattr(address, "updated_at"),
    }


async def list_addresses(db: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        select(DeliveryAddresses)
        .where(DeliveryAddresses.user_id == user_id)
        .order_by(DeliveryAddresses.is_default.desc(), DeliveryAddresses.updated_at.desc())
    )
    return [serialize_address(address) for address in result.scalars().all()]


async def get_user_address_or_404(db: AsyncSession, user_id: UUID, address_id: UUID) -> DeliveryAddresses:
    result = await db.execute(
        select(DeliveryAddresses).where(
            DeliveryAddresses.id == address_id,
            DeliveryAddresses.user_id == user_id,
        )
    )
    address = result.scalar_one_or_none()
    if address is None:
        raise HTTPException(status_code=404, detail="Address not found")
    return address


async def _unset_default_addresses(db: AsyncSession, user_id: UUID) -> None:
    await db.execute(
        update(DeliveryAddresses)
        .where(DeliveryAddresses.user_id == user_id, DeliveryAddresses.is_default.is_(True))
        .values(is_default=False)
    )


async def save_or_update_address(
    db: AsyncSession,
    user_id: UUID,
    data: AddressCreate | AddressUpdate,
    *,
    address_id: UUID | None = None,
) -> dict[str, Any]:
    if data.is_default:
        await _unset_default_addresses(db, user_id)

    if address_id is None:
        address = DeliveryAddresses(user_id=user_id, **data.model_dump())
        db.add(address)
    else:
        address = await get_user_address_or_404(db, user_id, address_id)
        for field, value in data.model_dump().items():
            setattr(address, field, value)

    await db.commit()
    await db.refresh(address)
    return serialize_address(address)


async def delete_address(db: AsyncSession, user_id: UUID, address_id: UUID) -> None:
    address = await get_user_address_or_404(db, user_id, address_id)
    await db.delete(address)
    await db.commit()


async def set_default_address(db: AsyncSession, user_id: UUID, address_id: UUID) -> dict[str, Any]:
    address = await get_user_address_or_404(db, user_id, address_id)
    await _unset_default_addresses(db, user_id)
    setattr(address, "is_default", True)
    await db.commit()
    await db.refresh(address)
    return serialize_address(address)
