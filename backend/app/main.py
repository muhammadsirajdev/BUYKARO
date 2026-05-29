import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.routers import admin_router, auth_router, chat_router, checkout_router, consumer_router, seller_router, webhooks_router
from app.ws.chat import router as ws_chat_router
from app.ws.redis_pubsub import chat_pubsub
from app.services.admin_service import warm_platform_analytics_cache
from app.services.redis_service import close_redis, get_redis

keepalive_task = None
admin_prewarm_task = None


async def keep_neon_awake():
    """Pings the database every 4 minutes to prevent Neon from sleeping."""
    while True:
        try:
            async with AsyncSessionLocal() as db:
                await db.execute(text("SELECT 1"))
                await db.commit()
        except Exception as e:
            print(f"Keepalive ping failed: {e}")
        await asyncio.sleep(240)


async def prewarm_admin_analytics_loop():
    """Keeps analytics Redis key hot between admin visits."""
    interval = max(30, settings.ADMIN_CACHE_PREWARM_INTERVAL)
    while True:
        try:
            if settings.ADMIN_CACHE_ENABLED and settings.ADMIN_CACHE_PREWARM_ENABLED:
                async with AsyncSessionLocal() as db:
                    await warm_platform_analytics_cache(db)
        except Exception as e:
            print(f"Admin analytics prewarm failed: {e}")
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global keepalive_task, admin_prewarm_task
    await get_redis()
    await chat_pubsub.start()
    keepalive_task = asyncio.create_task(keep_neon_awake())
    if settings.ADMIN_CACHE_ENABLED and settings.ADMIN_CACHE_PREWARM_ENABLED:
        try:
            async with AsyncSessionLocal() as db:
                await warm_platform_analytics_cache(db)
        except Exception as e:
            print(f"Initial admin analytics prewarm failed: {e}")
        admin_prewarm_task = asyncio.create_task(prewarm_admin_analytics_loop())
    yield
    if keepalive_task:
        keepalive_task.cancel()
    if admin_prewarm_task:
        admin_prewarm_task.cancel()
    await chat_pubsub.stop()
    await close_redis()


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SessionMiddleware, secret_key=settings.SECRET_KEY)

app.include_router(auth_router, prefix=settings.API_V1_PREFIX)
app.include_router(consumer_router, prefix=settings.API_V1_PREFIX)
app.include_router(checkout_router, prefix=settings.API_V1_PREFIX)
app.include_router(seller_router, prefix=settings.API_V1_PREFIX)
app.include_router(admin_router, prefix=settings.API_V1_PREFIX)
app.include_router(chat_router, prefix=settings.API_V1_PREFIX)
app.include_router(webhooks_router, prefix=settings.API_V1_PREFIX)
app.include_router(ws_chat_router, prefix=settings.API_V1_PREFIX)


@app.get("/health")
async def health_check():
    redis = await get_redis()
    await redis.ping()
    return {"status": "ok", "service": settings.APP_NAME}
