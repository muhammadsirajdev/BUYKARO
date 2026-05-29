from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.config import settings
from app.dependencies.seller import db_dependency, get_seller_profile_id
from app.schemas.seller import (
    CategorySummary,
    PaginatedSellerOrdersResponse,
    PaginatedSellerProductsResponse,
    ProductImageCreateRequest,
    ProductImageResponse,
    SellerBootstrapResponse,
    SellerDashboardResponse,
    SellerOrderResponse,
    SellerProductCreateRequest,
    SellerProductResponse,
    SellerProductUpdateRequest,
)
from app.services.catalog_service import (
    add_product_image,
    create_product,
    delete_product_image,
    get_seller_profile_by_id,
    soft_delete_product,
    toggle_product,
    update_product,
)
from app.services.order_service import get_seller_order, list_seller_orders, mark_as_shipped
from app.services.seller_service import (
    get_seller_bootstrap,
    get_seller_dashboard,
    get_seller_product,
    list_seller_categories,
    list_seller_products,
)

router = APIRouter(prefix="/seller", tags=["seller"])
seller_profile_dependency = Annotated[UUID, Depends(get_seller_profile_id)]


@router.get("/bootstrap", response_model=SellerBootstrapResponse)
async def get_seller_home_bootstrap(db: db_dependency, seller_profile_id: seller_profile_dependency) -> dict:
    return await get_seller_bootstrap(db, seller_profile_id)


@router.get("/dashboard", response_model=SellerDashboardResponse)
async def get_seller_dashboard_stats(db: db_dependency, seller_profile_id: seller_profile_dependency) -> dict:
    return await get_seller_dashboard(db, seller_profile_id)


@router.get("/categories", response_model=list[CategorySummary])
async def get_seller_categories(db: db_dependency, seller_profile_id: seller_profile_dependency) -> list[dict]:
    return await list_seller_categories(db)


@router.get("/products", response_model=PaginatedSellerProductsResponse)
async def list_products_for_seller(
    db: db_dependency,
    seller_profile_id: seller_profile_dependency,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict:
    return await list_seller_products(db, seller_profile_id, limit=limit, offset=offset)


@router.get("/products/{product_id}", response_model=SellerProductResponse)
async def get_product_for_seller(
    product_id: UUID,
    db: db_dependency,
    seller_profile_id: seller_profile_dependency,
) -> dict:
    return await get_seller_product(db, seller_profile_id, product_id)


@router.post("/products", response_model=SellerProductResponse, status_code=status.HTTP_201_CREATED)
async def create_seller_product(
    payload: SellerProductCreateRequest,
    db: db_dependency,
    seller_profile_id: seller_profile_dependency,
) -> dict:
    seller_profile = await get_seller_profile_by_id(db, seller_profile_id)
    return await create_product(
        db,
        seller_profile,
        title=payload.title,
        description=payload.description,
        price=payload.price,
        quantity=payload.quantity,
        category_id=payload.category_id,
    )


@router.put("/products/{product_id}", response_model=SellerProductResponse)
async def update_seller_product(
    product_id: UUID,
    payload: SellerProductUpdateRequest,
    db: db_dependency,
    seller_profile_id: seller_profile_dependency,
) -> dict:
    return await update_product(
        db,
        seller_profile_id,
        product_id,
        title=payload.title,
        description=payload.description,
        price=payload.price,
        quantity=payload.quantity,
        category_id=payload.category_id,
    )


@router.patch("/products/{product_id}/toggle", response_model=SellerProductResponse)
async def toggle_seller_product(
    product_id: UUID,
    db: db_dependency,
    seller_profile_id: seller_profile_dependency,
) -> dict:
    return await toggle_product(db, seller_profile_id, product_id)


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_seller_product(
    product_id: UUID,
    db: db_dependency,
    seller_profile_id: seller_profile_dependency,
) -> Response:
    await soft_delete_product(db, seller_profile_id, product_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/products/{product_id}/images",
    response_model=ProductImageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_seller_product_image(
    product_id: UUID,
    payload: ProductImageCreateRequest,
    db: db_dependency,
    seller_profile_id: seller_profile_dependency,
) -> dict:
    return await add_product_image(
        db,
        seller_profile_id,
        product_id,
        image_url=payload.image_url,
        alt_text=payload.alt_text,
        sort_order=payload.sort_order,
    )


@router.delete("/products/{product_id}/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_seller_product_image(
    product_id: UUID,
    image_id: UUID,
    db: db_dependency,
    seller_profile_id: seller_profile_dependency,
) -> Response:
    await delete_product_image(db, seller_profile_id, product_id, image_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/orders", response_model=PaginatedSellerOrdersResponse)
async def list_orders_for_seller(
    db: db_dependency,
    seller_profile_id: seller_profile_dependency,
    limit: int = Query(default=15, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    days: int = Query(default=settings.SELLER_ORDERS_DEFAULT_DAYS, ge=1, le=365),
) -> dict:
    return await list_seller_orders(
        db,
        seller_profile_id,
        limit=limit,
        offset=offset,
        days=days,
    )


@router.get("/orders/{order_id}", response_model=SellerOrderResponse)
async def get_order_for_seller(
    order_id: UUID,
    db: db_dependency,
    seller_profile_id: seller_profile_dependency,
) -> dict:
    return await get_seller_order(db, seller_profile_id, order_id)


@router.put("/orders/{order_id}/ship", response_model=SellerOrderResponse)
async def ship_order_for_seller(
    order_id: UUID,
    db: db_dependency,
    seller_profile_id: seller_profile_dependency,
) -> dict:
    return await mark_as_shipped(db, seller_profile_id, order_id)
