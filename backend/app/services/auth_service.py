import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

from fastapi import HTTPException
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.user import UserRole, Users


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def create_access_token(user_id: str, role: str) -> str:
    expire = datetime.now(UTC) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": user_id, "role": role, "type": "access", "exp": expire}
    return jwt.encode(payload, settings.SECRET_KEY, settings.ALGORITHM)


def create_refresh_token_raw() -> str:
    return secrets.token_hex(32)


def get_role_value(user: Users) -> str:
    role = getattr(user, "role")
    if isinstance(role, UserRole):
        return role.value
    return str(role)


def normalize_username_seed(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_]+", "_", value.lower()).strip("_")
    if len(cleaned) < 3:
        return "user"
    return cleaned[:50]


async def generate_unique_username(email: str, db: AsyncSession) -> str:
    base = normalize_username_seed(email.split("@", 1)[0])
    candidate = base
    suffix = 1

    while True:
        result = await db.execute(select(Users).where(Users.username == candidate))
        if result.scalar_one_or_none() is None:
            return candidate

        suffix += 1
        suffix_text = f"_{suffix}"
        candidate = f"{base[: 50 - len(suffix_text)]}{suffix_text}"


def build_frontend_auth_callback_url(access_token: str, refresh_token: str) -> str:
    return (
        f"{settings.FRONTEND_URL}/auth/callback?"
        f"{urlencode({'access_token': access_token, 'refresh_token': refresh_token})}"
    )


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="Could not validate user") from exc

    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid token type")

    return payload


def get_token_exp_timestamp(payload: dict[str, Any]) -> int:
    exp = payload.get("exp")
    if isinstance(exp, datetime):
        return int(exp.timestamp())
    if isinstance(exp, (int, float)):
        return int(exp)
    if isinstance(exp, str):
        try:
            return int(exp)
        except ValueError as exc:
            raise HTTPException(status_code=401, detail="Invalid token expiration") from exc
    raise HTTPException(status_code=401, detail="Invalid token expiration")
