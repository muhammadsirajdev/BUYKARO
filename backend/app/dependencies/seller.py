from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies.auth import require_seller
from app.services.seller_service import resolve_seller_profile_id

db_dependency = Annotated[AsyncSession, Depends(get_db)]
seller_user_dependency = Annotated[dict[str, str], Depends(require_seller)]


async def get_seller_profile_id(
    db: db_dependency,
    user: seller_user_dependency,
) -> UUID:
    return await resolve_seller_profile_id(db, UUID(user["user_id"]))
