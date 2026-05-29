import hashlib
import random
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status
from starlette.responses import RedirectResponse

from sqlalchemy import or_

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_password_hash, get_password_hash_async, verify_password_async
from app.dependencies.auth import oauth2_bearer
from app.models.auth_tokens import EmailVerificationTokens, PasswordResetOTPs, RefreshTokens
from app.models.store import SellerProfileStatus, SellerProfiles
from app.models.user import UserRole, Users
from app.schemas.auth import (
    ForgotPasswordRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    Token,
    VerifyEmailRequest,
)
from app.services.auth_service import (
    build_frontend_auth_callback_url,
    create_access_token,
    create_refresh_token_raw,
    decode_access_token,
    generate_unique_username,
    get_role_value,
    get_token_exp_timestamp,
    hash_token,
)
from app.services.oauth_service import get_google_oauth_client, get_google_redirect_uri
from app.services.cache_service import auth_session_key, consumer_cache_delete
from app.services.redis_service import blacklist_access_token
from app.workers.email_tasks import send_password_reset_otp, send_verification_email

router = APIRouter(prefix="/auth", tags=["auth"])
db_dependency = Annotated[AsyncSession, Depends(get_db)]


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(request: RegisterRequest, db: db_dependency) -> dict[str, str]:
    result = await db.execute(
        select(Users.email, Users.username).where(
            or_(Users.email == request.email, Users.username == request.username)
        )
    )
    existing = result.first()
    if existing:
        if existing.email == request.email:
            raise HTTPException(400, "Email already registered")
        raise HTTPException(400, "Username already taken")

    if request.role == UserRole.admin:
        raise HTTPException(status_code=403, detail="Cannot self-register as admin")

    hashed_password = get_password_hash(request.password)

    user = Users(
        email=request.email,
        username=request.username,
        full_name=request.full_name,
        hashed_password=hashed_password,
        role=request.role,
        is_active=True,
        is_verified=False,
        auth_provider="email",
    )
    db.add(user)
    await db.flush()

    if request.role == UserRole.seller:
        db.add(
            SellerProfiles(
                user_id=cast(Any, getattr(user, "id")),
                store_name=f"{request.full_name.strip()}'s Store"[:150],
                status=SellerProfileStatus.pending,
            )
        )

    raw_token = secrets.token_urlsafe(32)
    db.add(
        EmailVerificationTokens(
            user_id=cast(Any, getattr(user, "id")),
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
    )
    await db.commit()

    verify_url = f"{settings.FRONTEND_URL}/verify-email?token={raw_token}"

    if settings.SMTP_USERNAME:
        try:
            cast(Any, send_verification_email).delay(
                cast(str, getattr(user, "email")),
                cast(str, getattr(user, "full_name")),
                raw_token,
            )
        except Exception:
            print(f"\n[DEV] Celery/Redis unavailable — verify link:\n  {verify_url}\n")
    else:
        print(f"\n[DEV] SMTP not configured — verify link:\n  {verify_url}\n")

    return {"message": "Registered! Check your email to verify your account."}


@router.post("/verify-email")
async def verify_email(request: VerifyEmailRequest, db: db_dependency) -> dict[str, str]:
    result = await db.execute(
        select(EmailVerificationTokens).where(
            EmailVerificationTokens.token_hash == hash_token(request.token),
        )
    )
    record = result.scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=400, detail="Invalid or expired token")

    if bool(getattr(record, "is_used")):
        return {"message": "Email already verified. You can log in."}

    expires_at = cast(datetime, getattr(record, "expires_at"))
    if expires_at < datetime.now(UTC):
        raise HTTPException(status_code=400, detail="Invalid or expired token")

    user_result = await db.execute(select(Users).where(Users.id == getattr(record, "user_id")))
    user = user_result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=400, detail="Invalid or expired token")

    setattr(record, "is_used", True)
    setattr(user, "is_verified", True)
    await db.commit()

    return {"message": "Email verified! You can now log in."}


@router.get("/google/login")
async def google_login(request: Request, role: UserRole = UserRole.consumer):
    if role == UserRole.admin:
        raise HTTPException(status_code=403, detail="Cannot self-register as admin")

    request.session["google_auth_role"] = role.value
    google_client = get_google_oauth_client()
    return await google_client.authorize_redirect(request, get_google_redirect_uri(request))


@router.get("/google/callback")
async def google_callback(request: Request, db: db_dependency) -> RedirectResponse:
    google_client = get_google_oauth_client()
    requested_role = request.session.pop("google_auth_role", UserRole.consumer.value)
    google_role = UserRole.seller if requested_role == UserRole.seller.value else UserRole.consumer
    try:
        token = await google_client.authorize_access_token(request)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Google authentication failed") from exc

    user_info = token.get("userinfo")
    if user_info is None:
        user_info = await google_client.parse_id_token(request, token)

    if not isinstance(user_info, dict):
        raise HTTPException(status_code=400, detail="Google authentication failed")

    email = user_info.get("email")
    if not isinstance(email, str) or not email:
        raise HTTPException(status_code=400, detail="Google account email is unavailable")

    email_verified = user_info.get("email_verified")
    if email_verified is False:
        raise HTTPException(status_code=400, detail="Google email address is not verified")

    result = await db.execute(select(Users).where(Users.email == email))
    user = result.scalar_one_or_none()
    if user is None:
        full_name = user_info.get("name")
        if not isinstance(full_name, str) or not full_name.strip():
            full_name = email.split("@", 1)[0]

        user = Users(
            email=email,
            username=await generate_unique_username(email, db),
            full_name=full_name.strip(),
            hashed_password=None,
            role=google_role,
            is_active=True,
            is_verified=True,
            auth_provider="google",
        )
        db.add(user)
        await db.flush()

        if google_role == UserRole.seller:
            db.add(
                SellerProfiles(
                    user_id=cast(Any, getattr(user, "id")),
                    store_name=f"{full_name.strip()}'s Store"[:150],
                    status=SellerProfileStatus.pending,
                )
            )
    else:
        setattr(user, "is_verified", True)
        setattr(user, "auth_provider", "google")
        full_name = user_info.get("name")
        if isinstance(full_name, str) and full_name.strip():
            setattr(user, "full_name", full_name.strip())

    raw_refresh = create_refresh_token_raw()
    db.add(
        RefreshTokens(
            user_id=cast(Any, getattr(user, "id")),
            token_hash=hash_token(raw_refresh),
            expires_at=datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        )
    )
    await db.commit()

    access_token = create_access_token(str(getattr(user, "id")), get_role_value(user))
    return RedirectResponse(url=build_frontend_auth_callback_url(access_token, raw_refresh))


@router.post("/token", response_model=Token)
async def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: db_dependency,
) -> Token:
    result = await db.execute(select(Users).where(Users.email == form_data.username))
    user = result.scalar_one_or_none()
    now = datetime.now(UTC)

    if user is None:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not bool(getattr(user, "is_active", True)):
        raise HTTPException(status_code=403, detail="Account is inactive")

    locked_until = cast(datetime | None, getattr(user, "locked_until", None))
    if locked_until is not None and locked_until > now:
        raise HTTPException(status_code=403, detail="Account locked. Try again later.")

    hashed_password = cast(str | None, getattr(user, "hashed_password", None))
    if hashed_password is None or not await verify_password_async(form_data.password, hashed_password):
        failed_attempts = int(getattr(user, "failed_attempts", 0) or 0) + 1
        setattr(user, "failed_attempts", failed_attempts)
        if failed_attempts >= 5:
            setattr(user, "locked_until", now + timedelta(minutes=15))
        await db.commit()
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not bool(getattr(user, "is_verified", False)):
        raise HTTPException(status_code=403, detail="Please verify your email first")

    setattr(user, "failed_attempts", 0)
    setattr(user, "locked_until", None)

    raw_refresh = create_refresh_token_raw()
    db.add(
        RefreshTokens(
            user_id=cast(Any, getattr(user, "id")),
            token_hash=hash_token(raw_refresh),
            expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        )
    )
    await db.commit()

    return Token(
        access_token=create_access_token(str(getattr(user, "id")), get_role_value(user)),
        refresh_token=raw_refresh,
    )


@router.post("/refresh", response_model=Token)
async def refresh_tokens(request: RefreshRequest, db: db_dependency) -> Token:
    result = await db.execute(
        select(RefreshTokens).where(
            RefreshTokens.token_hash == hash_token(request.refresh_token),
            RefreshTokens.is_revoked.is_(False),
        )
    )
    record = result.scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    expires_at = cast(datetime, getattr(record, "expires_at"))
    if expires_at < datetime.now(UTC):
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    user_result = await db.execute(select(Users).where(Users.id == getattr(record, "user_id")))
    user = user_result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    setattr(record, "is_revoked", True)
    new_refresh = create_refresh_token_raw()
    db.add(
        RefreshTokens(
            user_id=cast(Any, getattr(user, "id")),
            token_hash=hash_token(new_refresh),
            expires_at=datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        )
    )
    await db.commit()

    return Token(
        access_token=create_access_token(str(getattr(user, "id")), get_role_value(user)),
        refresh_token=new_refresh,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: RefreshRequest,
    db: db_dependency,
    access_token: Annotated[str, Depends(oauth2_bearer)],
) -> None:
    payload = decode_access_token(access_token)
    await blacklist_access_token(access_token, get_token_exp_timestamp(payload))

    token_hash = hashlib.sha256(access_token.encode()).hexdigest()
    await consumer_cache_delete(auth_session_key(token_hash))

    result = await db.execute(
        select(RefreshTokens).where(RefreshTokens.token_hash == hash_token(request.refresh_token))
    )
    record = result.scalar_one_or_none()
    if record is not None:
        setattr(record, "is_revoked", True)
        await db.commit()


@router.post("/forgot-password")
async def forgot_password(request: ForgotPasswordRequest, db: db_dependency) -> dict[str, str]:
    result = await db.execute(select(Users).where(Users.email == request.email))
    user = result.scalar_one_or_none()
    if user is None:
        return {"message": "If that email exists, an OTP has been sent."}

    otp = f"{random.randint(0, 999999):06d}"
    db.add(
        PasswordResetOTPs(
            user_id=cast(Any, getattr(user, "id")),
            otp_hash=hash_token(otp),
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
    )
    await db.commit()

    if settings.SMTP_USERNAME:
        try:
            cast(Any, send_password_reset_otp).delay(cast(str, getattr(user, "email")), otp)
        except Exception:
            print(f"\n[DEV] Celery/Redis unavailable — OTP for {getattr(user, 'email')}: {otp}\n")
    else:
        print(f"\n[DEV] SMTP not configured — OTP for {getattr(user, 'email')}: {otp}\n")

    return {"message": "If that email exists, an OTP has been sent."}


@router.post("/reset-password")
async def reset_password(request: ResetPasswordRequest, db: db_dependency) -> dict[str, str]:
    user_result = await db.execute(select(Users).where(Users.email == request.email))
    user = user_result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=400, detail="Invalid OTP")

    record_result = await db.execute(
        select(PasswordResetOTPs).where(
            PasswordResetOTPs.user_id == getattr(user, "id"),
            PasswordResetOTPs.otp_hash == hash_token(request.otp),
            PasswordResetOTPs.is_used.is_(False),
        )
    )
    record = record_result.scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")

    expires_at = cast(datetime, getattr(record, "expires_at"))
    if expires_at < datetime.now(UTC):
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")

    setattr(record, "is_used", True)
    setattr(user, "hashed_password", await get_password_hash_async(request.new_password))

    await db.execute(
        update(RefreshTokens)
        .where(RefreshTokens.user_id == getattr(user, "id"))
        .values(is_revoked=True)
    )
    await db.commit()

    return {"message": "Password reset successful. Please log in again."}