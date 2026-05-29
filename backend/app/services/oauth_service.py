from typing import Any

from fastapi import Request

from authlib.integrations.starlette_client import OAuth

from app.core.config import settings

oauth = OAuth()

oauth.register(
    name="google",
    client_id=settings.GOOGLE_CLIENT_ID,
    client_secret=settings.GOOGLE_CLIENT_SECRET,
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"},
)


def get_google_oauth_client() -> Any:
    client = oauth.create_client("google")
    if client is None:
        raise RuntimeError("Google OAuth client is not configured")
    return client


def get_google_redirect_uri(request: Request) -> str:
    configured_redirect_uri = settings.GOOGLE_REDIRECT_URI.strip()
    if configured_redirect_uri:
        return configured_redirect_uri

    frontend_base = settings.FRONTEND_URL.rstrip("/")
    return f"{frontend_base}{settings.API_V1_PREFIX}/auth/google/callback"
