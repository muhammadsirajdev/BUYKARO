from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies.auth import require_admin
from app.models.store import SellerProfileStatus
from app.schemas.admin import (
    AdminCategoryResponse,
    AdminProductResponse,
    AdminSellerResponse,
    CategoryCreateRequest,
    CategoryUpdateRequest,
    PlatformAnalyticsResponse,
    ProductModerationRequest,
    SellerModerationRequest,
)
from app.services.admin_service import (
    create_category,
    get_platform_analytics,
    list_categories,
    list_products_for_moderation,
    list_sellers,
    moderate_product,
    moderate_seller,
    update_category,
)

router = APIRouter(prefix="/admin", tags=["admin"])
db_dependency = Annotated[AsyncSession, Depends(get_db)]
admin_dependency = Annotated[dict[str, str], Depends(require_admin)]


@router.get("/sellers", response_model=list[AdminSellerResponse])
async def get_sellers(
    db: db_dependency,
    _: admin_dependency,
    status_filter: SellerProfileStatus | None = Query(default=None, alias="status"),
) -> list[dict]:
    return await list_sellers(db, status=status_filter)


@router.patch("/sellers/{seller_profile_id}/status", response_model=AdminSellerResponse)
async def update_seller_status(
    seller_profile_id: UUID,
    payload: SellerModerationRequest,
    db: db_dependency,
    _: admin_dependency,
) -> dict:
    return await moderate_seller(
        db,
        seller_profile_id,
        status=payload.status,
        moderation_notes=payload.moderation_notes,
    )


@router.get("/products", response_model=list[AdminProductResponse])
async def get_products_for_moderation(db: db_dependency, _: admin_dependency) -> list[dict]:
    return await list_products_for_moderation(db)


@router.patch("/products/{product_id}/moderation", response_model=AdminProductResponse)
async def update_product_moderation(
    product_id: UUID,
    payload: ProductModerationRequest,
    db: db_dependency,
    _: admin_dependency,
) -> dict:
    return await moderate_product(
        db,
        product_id,
        moderation_status=payload.moderation_status,
        is_active=payload.is_active,
    )


@router.post("/categories", response_model=AdminCategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_new_category(
    payload: CategoryCreateRequest,
    db: db_dependency,
    _: admin_dependency,
) -> dict:
    return await create_category(db, name=payload.name)


@router.get("/categories", response_model=list[AdminCategoryResponse])
async def get_categories(db: db_dependency, _: admin_dependency) -> list[dict]:
    return await list_categories(db)


@router.patch("/categories/{category_id}", response_model=AdminCategoryResponse)
async def patch_category(
    category_id: UUID,
    payload: CategoryUpdateRequest,
    db: db_dependency,
    _: admin_dependency,
) -> dict:
    return await update_category(
        db,
        category_id,
        name=payload.name,
        is_active=payload.is_active,
    )


@router.get("/analytics/summary", response_model=PlatformAnalyticsResponse)
async def get_analytics_summary(db: db_dependency, _: admin_dependency) -> dict:
    return await get_platform_analytics(db)
