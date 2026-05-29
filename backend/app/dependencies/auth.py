import hashlib
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer

from app.core.config import settings
from app.services.auth_service import decode_access_token
from app.services.cache_service import (
    auth_session_key,
    consumer_cache_get,
    consumer_cache_set,
)
from app.services.redis_service import is_access_token_blacklisted

oauth2_bearer = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_PREFIX}/auth/token")


async def get_current_user(token: Annotated[str, Depends(oauth2_bearer)]) -> dict[str, str]:
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    cache_key = auth_session_key(token_hash)
    cached_session = await consumer_cache_get(cache_key)
    if cached_session is not None:
        return cached_session

    payload = decode_access_token(token)
    if await is_access_token_blacklisted(token):
        raise HTTPException(status_code=401, detail="Token has been revoked")

    user_id = payload.get("sub")
    role = payload.get("role")
    if not isinstance(user_id, str) or not isinstance(role, str):
        raise HTTPException(status_code=401, detail="Could not validate user")

    session = {"user_id": user_id, "role": role}
    await consumer_cache_set(cache_key, session, ttl_seconds=settings.CONSUMER_CACHE_AUTH_SESSION_TTL)
    return session


async def require_admin(user: Annotated[dict[str, str], Depends(get_current_user)]) -> dict[str, str]:
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admins only")
    return user


async def require_seller(user: Annotated[dict[str, str], Depends(get_current_user)]) -> dict[str, str]:
    if user["role"] not in ("seller", "admin"):
        raise HTTPException(status_code=403, detail="Sellers only")
    return user


async def require_consumer(user: Annotated[dict[str, str], Depends(get_current_user)]) -> dict[str, str]:
    if user["role"] not in ("consumer", "admin"):
        raise HTTPException(status_code=403, detail="Consumers only")
    return user
