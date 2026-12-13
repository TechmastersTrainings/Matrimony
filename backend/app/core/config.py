import secrets
from typing import Any, List, Optional, Union
from pydantic import AnyHttpUrl, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_EPHEMERAL_DEV_JWT_SECRET = secrets.token_urlsafe(32)


class Settings(BaseSettings):
    # Application Info
    APP_NAME: str = "Christian Matrimony Backend API"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    API_V1_STR: str = "/api/v1"
    LOG_LEVEL: str = "INFO"

    # Security & JWT (Never hardcode production secrets in source control)
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # OTP Configuration
    OTP_EXPIRE_MINUTES: int = 10
    OTP_TEST_MODE: bool = False
    DEFAULT_TEST_OTP: Optional[str] = None
    REQUIRE_LOGIN_OTP: bool = False

    # Frontend URL for email CTA links
    FRONTEND_URL: str = "https://shalomweddings.in"

    # CORS Settings
    CORS_ORIGINS: Union[List[str], str] = [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3001",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "https://shalomweddings.in",
        "https://www.shalomweddings.in",
        "https://admin.shalomweddings.in",
        "https://matrimony-psi-wheat.vercel.app",
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Any) -> List[str]:
        if isinstance(v, str):
            v_stripped = v.strip()
            if v_stripped == "*":
                return ["*"]
            if v_stripped.startswith("[") and v_stripped.endswith("]"):
                import json
                try:
                    parsed = json.loads(v_stripped)
                    if isinstance(parsed, list):
                        return [str(i).strip() for i in parsed if str(i).strip()]
                except Exception:
                    pass
            return [i.strip() for i in v_stripped.split(",") if i.strip()]
        elif isinstance(v, list):
            return [str(i).strip() for i in v if str(i).strip()]
        return ["*"]

    # Database Configuration (Neon Lakebase Postgres or Managed SQL)
    DATABASE_URL: Optional[str] = None
    DATABASE_URL_UNPOOLED: Optional[str] = None
    DB_HOST: Optional[str] = None
    DB_PORT: Optional[int] = 5432
    DB_USER: Optional[str] = None
    DB_PASSWORD: Optional[str] = None
    DB_NAME: Optional[str] = "neondb"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800

    def get_database_url(self) -> str:
        """Resolves database URL from DATABASE_URL or structured DB_* env vars."""
        if self.DATABASE_URL and self.DATABASE_URL.strip():
            return self.DATABASE_URL.strip()
        if self.DB_HOST and self.DB_USER and self.DB_PASSWORD:
            port = self.DB_PORT or 5432
            db_name = self.DB_NAME or "neondb"
            return f"postgresql+psycopg2://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{port}/{db_name}?sslmode=require"
        return ""

    # Redis Configuration (Upstash Redis)
    REDIS_URL: Optional[str] = None
    REDIS_TOKEN: Optional[str] = None

    # Object Storage Configuration (Cloudflare R2)
    R2_ACCOUNT_ID: Optional[str] = None
    R2_ACCESS_KEY_ID: Optional[str] = None
    R2_SECRET_ACCESS_KEY: Optional[str] = None
    R2_BUCKET_NAME: Optional[str] = "christian-matrimony-media"
    R2_PUBLIC_URL: Optional[str] = None

    # Monitoring & Error Reporting
    SENTRY_DSN: Optional[str] = None

    # Payment Gateway Configuration (Razorpay)
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    ALLOW_PAYMENT_SIMULATION: bool = False
    # SMS & WhatsApp Gateway Configuration
    INDIAN_SMS_PROVIDER_API_KEY: Optional[str] = None
    FAST2SMS_API_KEY: Optional[str] = None
    MSG91_AUTH_KEY: Optional[str] = None
    MSG91_TEMPLATE_ID: Optional[str] = None
    TWILIO_ACCOUNT_SID: Optional[str] = None
    TWILIO_AUTH_TOKEN: Optional[str] = None
    TWILIO_PHONE_NUMBER: Optional[str] = None
    UPI_PAYMENT_GATEWAY_KEY: Optional[str] = None
    UPI_PAYWAY_SECRET: Optional[str] = None
    FIREBASE_CREDENTIALS_PATH: Optional[str] = None
    SMTP_HOST: Optional[str] = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM_EMAIL: Optional[str] = None
    SMTP_FROM_NAME: str = "Shalom Christian Matrimony"

    # Super Admin Bootstrap (Injected strictly via Render env vars or Cloudflare R2 object; never hardcoded)
    ADMIN_EMAIL: Optional[str] = None
    ADMIN_MOBILE: Optional[str] = None
    ADMIN_PASSWORD: Optional[str] = None
    ADMIN_R2_KEY: Optional[str] = None

    @model_validator(mode="after")
    def _ensure_dev_jwt_secret(self) -> "Settings":
        if not self.JWT_SECRET_KEY and str(self.ENVIRONMENT).lower() != "production":
            self.JWT_SECRET_KEY = _EPHEMERAL_DEV_JWT_SECRET
        return self

    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
