from pydantic import ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        validate_default=True,
    )

    APP_NAME: str = "BuyKaro API"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    DATABASE_URL: str = ""
    REDIS_URL: str = "redis://localhost:6379/0"

    ADMIN_CACHE_ENABLED: bool = True
    ADMIN_CACHE_ANALYTICS_TTL: int = 180
    ADMIN_CACHE_CATEGORIES_TTL: int = 300
    ADMIN_CACHE_SELLERS_TTL: int = 30
    ADMIN_CACHE_PRODUCTS_TTL: int = 30
    ADMIN_CACHE_PREWARM_ENABLED: bool = True
    ADMIN_CACHE_PREWARM_INTERVAL: int = 90

    CONSUMER_CACHE_ENABLED: bool = True
    CONSUMER_CACHE_PRODUCTS_TTL: int = 60
    CONSUMER_CACHE_PRODUCT_DETAIL_TTL: int = 60
    CONSUMER_CACHE_CATEGORIES_TTL: int = 300
    CONSUMER_CACHE_CART_TTL: int = 30
    CONSUMER_CACHE_ORDERS_TTL: int = 120
    CONSUMER_CACHE_AUTH_SESSION_TTL: int = 300

    SELLER_CACHE_ENABLED: bool = True
    SELLER_CACHE_DASHBOARD_TTL: int = 60
    SELLER_CACHE_PRODUCTS_TTL: int = 90
    SELLER_CACHE_ORDERS_TTL: int = 120
    SELLER_CACHE_LOW_STOCK_TTL: int = 300
    SELLER_CACHE_CATEGORIES_TTL: int = 300
    SELLER_CACHE_PROFILE_TTL: int = 300
    SELLER_CACHE_BOOTSTRAP_TTL: int = 60
    SELLER_LOW_STOCK_THRESHOLD: int = 5
    SELLER_ORDERS_DEFAULT_DAYS: int = 30

    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    JWT_PRIVATE_KEY: str = ""
    JWT_PUBLIC_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = ""

    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    FROM_EMAIL: str = "noreply@buykaro.com"
    FRONTEND_URL: str = "http://localhost:5173"

    WEBHOOK_SECRET: str = ""

    STRIPE_SECRET_KEY: str = ""
    STRIPE_PUBLISHABLE_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    STRIPE_CURRENCY: str = "pkr"
    COURIER_CHARGE_PCT: float = 0.05

    CHAT_CACHE_ENABLED: bool = True
    CHAT_CACHE_CONVERSATIONS_TTL: int = 30
    CHAT_CACHE_MESSAGES_TTL: int = 120
    CHAT_CACHE_CONVERSATION_TTL: int = 300
    CHAT_CACHE_UNREAD_TTL: int = 10
    CHAT_MESSAGE_MAX_LENGTH: int = 2000
    CHAT_RATE_LIMIT_MESSAGES_PER_MIN: int = 10
    CHAT_RATE_LIMIT_CONVERSATIONS_PER_HOUR: int = 30
    CHAT_WS_PING_INTERVAL: int = 30
    CHAT_ONLINE_TTL: int = 60
    WEBHOOK_TIMEOUT_SECONDS: int = 30

    @field_validator(
        "DATABASE_URL",
        "SECRET_KEY",
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "WEBHOOK_SECRET",
    )
    @classmethod
    def validate_required_settings(cls, value: str, info: ValidationInfo) -> str:
        if not value.strip():
            raise ValueError(f"{info.field_name} is required")
        return value


settings = Settings()
broker_connection_retry_on_startup = True
