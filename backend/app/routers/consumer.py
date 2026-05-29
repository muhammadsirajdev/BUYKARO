from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.dependencies.auth import require_consumer
from app.schemas.consumer import (
    AddCartItemRequest,
    CartResponse,
    ConsumerOrderQueryResponse,
    ConsumerOrderResponse,
    CreateProductCommentRequest,
    ProductCommentResponse,
    ProductDetailResponse,
    ProductQueryResponse,
    UpdateCartItemRequest,
)
from app.services.cache_service import (
    consumer_cache_get,
    consumer_cache_set,
    consumer_categories_key,
)
from app.services.cart_service import add_cart_item, get_cart_response, remove_cart_item, update_cart_item
from app.services.catalog_service import (
    create_product_comment,
    get_public_product_detail_or_404,
    list_public_products,
)
from app.services.admin_service import list_categories
from app.services.order_service import get_consumer_order, list_consumer_orders

router = APIRouter(tags=["consumer"])
db_dependency = Annotated[AsyncSession, Depends(get_db)]
consumer_dependency = Annotated[dict[str, str], Depends(require_consumer)]


@router.get("/products", response_model=ProductQueryResponse)
async def list_products(
    db: db_dependency,
    search: str | None = None,
    category_id: UUID | None = None,
    seller_id: UUID | None = None,
    sort_by: str = Query(default="created_at", pattern="^(created_at|price|title)$"),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    randomize: bool = False,
) -> dict:
    return await list_public_products(
        db,
        search=search,
        category_id=category_id,
        seller_id=seller_id,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
        randomize=randomize,
    )


@router.get("/products/{product_id}", response_model=ProductDetailResponse)
async def get_product(product_id: UUID, db: db_dependency) -> dict:
    return await get_public_product_detail_or_404(db, product_id)


@router.get("/categories")
async def get_categories(db: db_dependency) -> list[dict]:
    cache_key = consumer_categories_key()
    cached = await consumer_cache_get(cache_key)
    if cached is not None:
        return cached

    result = await list_categories(db)
    await consumer_cache_set(cache_key, result, ttl_seconds=settings.CONSUMER_CACHE_CATEGORIES_TTL)
    return result


@router.post(
    "/products/{product_id}/comments",
    response_model=ProductCommentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_comment_for_product(
    product_id: UUID,
    payload: CreateProductCommentRequest,
    db: db_dependency,
    user: consumer_dependency,
) -> dict:
    return await create_product_comment(
        db,
        UUID(user["user_id"]),
        product_id,
        body=payload.body,
    )


@router.get("/cart", response_model=CartResponse)
async def get_cart(db: db_dependency, user: consumer_dependency) -> dict:
    return await get_cart_response(db, UUID(user["user_id"]))


@router.post("/cart/items", response_model=CartResponse, status_code=status.HTTP_201_CREATED)
async def add_item_to_cart(payload: AddCartItemRequest, db: db_dependency, user: consumer_dependency) -> dict:
    return await add_cart_item(
        db,
        UUID(user["user_id"]),
        product_id=payload.product_id,
        quantity=payload.quantity,
    )


@router.put("/cart/items/{product_id}", response_model=CartResponse)
async def update_cart_item_quantity(
    product_id: UUID,
    payload: UpdateCartItemRequest,
    db: db_dependency,
    user: consumer_dependency,
) -> dict:
    return await update_cart_item(
        db,
        UUID(user["user_id"]),
        product_id=product_id,
        quantity=payload.quantity,
    )


@router.delete("/cart/items/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_cart_item(product_id: UUID, db: db_dependency, user: consumer_dependency) -> Response:
    await remove_cart_item(db, UUID(user["user_id"]), product_id=product_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)



@router.get("/orders", response_model=ConsumerOrderQueryResponse)
async def list_orders(
    db: db_dependency,
    user: consumer_dependency,
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
) -> dict:
    return await list_consumer_orders(db, UUID(user["user_id"]), limit=limit, offset=offset)


@router.get("/orders/{order_id}", response_model=ConsumerOrderResponse)
async def get_order(order_id: UUID, db: db_dependency, user: consumer_dependency) -> dict:
    return await get_consumer_order(db, UUID(user["user_id"]), order_id)
