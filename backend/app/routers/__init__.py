from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.chat import router as chat_router
from app.routers.checkout import router as checkout_router
from app.routers.consumer import router as consumer_router
from app.routers.seller import router as seller_router
from app.routers.webhooks import router as webhooks_router

__all__ = [
    "auth_router",
    "consumer_router",
    "seller_router",
    "admin_router",
    "chat_router",
    "checkout_router",
    "webhooks_router",
]
