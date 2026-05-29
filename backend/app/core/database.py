from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


def normalize_database_url(database_url: str) -> str:
    """
    asyncpg expects a narrower set of query params than libpq/psycopg URLs.
    Normalize managed Postgres URLs so hosted/local DATABASE_URL values work
    without manual edits to provider-issued connection strings.
    """

    parts = urlsplit(database_url)
    scheme = parts.scheme
    if scheme in ("postgresql", "postgres"):
        scheme = "postgresql+asyncpg"
    elif scheme == "postgresql+psycopg2":
        scheme = "postgresql+asyncpg"

    query = parse_qsl(parts.query, keep_blank_values=True)
    normalized_query: list[tuple[str, str]] = []
    ignored_params = {"channel_binding"}

    for key, value in query:
        if key == "sslmode":
            normalized_query.append(("ssl", value))
        elif key in ignored_params:
            continue
        else:
            normalized_query.append((key, value))

    return urlunsplit(
        (scheme, parts.netloc, parts.path, urlencode(normalized_query), parts.fragment)
    )

# The engine is the connection pool. asyncpg is the async postgres driver.
engine = create_async_engine(
    normalize_database_url(settings.DATABASE_URL),
    pool_size=2,          # ⬇️ Reduced from 10 (free tier can't handle 10)
    max_overflow=5,       # ⬇️ Reduced from 20
    pool_pre_ping=True,   # ✅ Keep this - checks if connection is alive
    pool_recycle=60,      # ⬆️ Changed from 300 to 60 seconds
    pool_timeout=30,      # ⏱️ New: Wait 30 seconds for a connection
    echo=settings.ENVIRONMENT == "development",
)

# Factory that creates new sessions
AsyncSessionLocal = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)

class Base(DeclarativeBase):
    pass

# Dependency for FastAPI routes — yields a session, auto-closes it
async def get_db():
    async with AsyncSessionLocal() as session:
        yield session