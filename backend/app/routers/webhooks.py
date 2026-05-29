from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.services.payment_webhook_service import process_stripe_webhook

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
db_dependency = Annotated[AsyncSession, Depends(get_db)]


@router.post("/stripe")
async def stripe_webhook(request: Request, db: db_dependency) -> Response:
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")
    if not sig_header:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing Stripe signature")

    try:
        await process_stripe_webhook(db, payload, sig_header)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return Response(status_code=status.HTTP_200_OK)
