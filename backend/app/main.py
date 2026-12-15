import os
from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
import sentry_sdk
from sqlalchemy.orm import Session

from backend.app.api.v1.health import router as health_router
from backend.app.api.v1.router import api_v1_router
from backend.app.core.config import settings
from backend.app.core.exceptions import (
    AppException,
    app_exception_handler,
    global_exception_handler,
    http_exception_handler,
    validation_exception_handler,
)
from backend.app.core.logger import logger
from backend.app.core.security import hash_password
from backend.app.models import *  # Import all models to register with Base
from backend.app.models.enums import AccountStatus, UserRole
from backend.app.models.user import User
from backend.app.services.database import Base, get_engine, get_session_factory
from backend.app.services.payment_service import PaymentService

# Initialize Sentry Monitoring (disabled in test environments)
sentry_dsn = os.getenv("SENTRY_DSN") or settings.SENTRY_DSN
if sentry_dsn and str(settings.ENVIRONMENT).lower() not in ("test", "testing"):
    try:
        sentry_sdk.init(
            dsn=sentry_dsn,
            environment=settings.ENVIRONMENT,
            traces_sample_rate=1.0 if settings.ENVIRONMENT == "development" else 0.1,
        )
        logger.info("Sentry monitoring initialized successfully.")
    except Exception as sentry_err:
        logger.warning(f"Sentry initialization skipped: {sentry_err}")


def _load_admin_bootstrap_from_r2() -> Optional[dict]:
    """Optional encrypted/private JSON bootstrap config stored in Cloudflare R2 under ADMIN_R2_KEY."""
    r2_key = getattr(settings, "ADMIN_R2_KEY", None)
    if not r2_key:
        return None
    try:
        import json
        from backend.app.services.storage import CloudflareR2StorageService, get_storage_service

        storage = get_storage_service()
        if not isinstance(storage, CloudflareR2StorageService):
            logger.warning("ADMIN_R2_KEY configured, but Cloudflare R2 storage is unavailable.")
            return None
        raw = storage.get_file(r2_key)
        data = json.loads(raw.decode("utf-8"))
        if isinstance(data, dict):
            return data
    except Exception as e:
        logger.warning(f"Failed to load admin bootstrap config from R2 ({r2_key}): {e}")
    return None


def seed_default_admin(db: Session):
    """Bootstraps Super Admin strictly from Render env vars or Cloudflare R2 config. Never uses hardcoded credentials."""
    from backend.app.core.security import verify_password
    from sqlalchemy.exc import IntegrityError

    admin_email = getattr(settings, "ADMIN_EMAIL", None)
    admin_mobile = getattr(settings, "ADMIN_MOBILE", None)
    admin_password = getattr(settings, "ADMIN_PASSWORD", None)
    admin_password_hash = None

    if not (admin_email and admin_mobile and admin_password):
        r2_cfg = _load_admin_bootstrap_from_r2()
        if r2_cfg:
            admin_email = admin_email or r2_cfg.get("email")
            admin_mobile = admin_mobile or r2_cfg.get("mobile_number") or r2_cfg.get("mobile")
            admin_password = admin_password or r2_cfg.get("password")
            admin_password_hash = r2_cfg.get("password_hash")

    if not admin_email or not admin_mobile or not (admin_password or admin_password_hash):
        logger.info("No ADMIN bootstrap credentials provided in env/R2; skipping Super Admin auto-seed.")
        return

    admin_email_clean = str(admin_email).strip().lower()
    admin_mobile_clean = str(admin_mobile).strip()[-10:]
    hashed = str(admin_password_hash) if admin_password_hash else hash_password(str(admin_password))

    admin_user = db.query(User).filter(
        (User.email == admin_email_clean) | (User.mobile_number == admin_mobile_clean)
    ).first()
    try:
        if not admin_user:
            admin_user = User(
                email=admin_email_clean,
                mobile_number=admin_mobile_clean,
                password_hash=hashed,
                role=UserRole.SUPER_ADMIN,
                account_status=AccountStatus.ACTIVE,
                is_mobile_verified=True,
                is_email_verified=True,
            )
            db.add(admin_user)
            db.commit()
            logger.info(f"Super Admin bootstrapped cleanly from external configuration: {admin_email_clean}")
        else:
            changed = False
            if admin_user.role != UserRole.SUPER_ADMIN:
                setattr(admin_user, "role", UserRole.SUPER_ADMIN)
                changed = True
            if admin_password and not verify_password(str(admin_password), str(admin_user.password_hash or "")):
                setattr(admin_user, "password_hash", hashed)
                changed = True
            elif admin_password_hash and admin_user.password_hash != hashed:
                setattr(admin_user, "password_hash", hashed)
                changed = True
            if changed:
                db.commit()
                logger.info(f"Super Admin configuration synced for: {admin_email_clean}")
    except IntegrityError:
        db.rollback()
        logger.info("Super Admin already initialized by peer worker.")


def ensure_jwt_signing_secret(db: Optional[Session]) -> None:
    """Ensure JWT_SECRET_KEY is configured cleanly across all workers without hardcoding secrets."""
    if getattr(settings, "JWT_SECRET_KEY", ""):
        return

    import secrets
    from sqlalchemy.exc import IntegrityError
    from backend.app.models.settings import PlatformSetting

    generated = secrets.token_urlsafe(48)
    if db is not None:
        try:
            row = db.query(PlatformSetting).filter(PlatformSetting.key == "jwt_signing_secret").first()
            if not row:
                row = PlatformSetting(
                    key="jwt_signing_secret",
                    value=generated,
                    description="Auto-generated runtime JWT signing key when JWT_SECRET_KEY env var is unset",
                    category="SYSTEM_SECRET",
                )
                db.add(row)
                db.commit()
                db.refresh(row)
            if row and row.value:
                settings.JWT_SECRET_KEY = str(row.value)
                logger.warning(
                    "JWT_SECRET_KEY env var not set; using shared persistent secret from platform_settings. "
                    "Set JWT_SECRET_KEY in Render Environment Variables for explicit key control."
                )
                return
        except IntegrityError:
            db.rollback()
            row = db.query(PlatformSetting).filter(PlatformSetting.key == "jwt_signing_secret").first()
            if row and row.value:
                settings.JWT_SECRET_KEY = str(row.value)
                return
        except Exception as e:
            db.rollback()
            logger.warning(f"Could not sync jwt_signing_secret from database: {e}")

    settings.JWT_SECRET_KEY = generated
    logger.critical("JWT_SECRET_KEY env var and DB secret unavailable; generated temporary in-memory key.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {settings.APP_NAME} in [{settings.ENVIRONMENT}] environment.")

    # Initialize & sync DB schema
    db_initialized = False
    try:
        from backend.app.services.database import ensure_postgres_schema_sync
        engine = get_engine()
        if engine:
            Base.metadata.create_all(bind=engine)
            ensure_postgres_schema_sync(engine)
            logger.info("Database tables verified and synced successfully.")
            factory = get_session_factory()
            if factory:
                with factory() as db:
                    from sqlalchemy.exc import IntegrityError
                    ensure_jwt_signing_secret(db)
                    try:
                        PaymentService.initialize_default_plans(db)
                    except IntegrityError:
                        db.rollback()
                        logger.info("Default subscription plans already initialized by peer worker.")
                    seed_default_admin(db)
                    db_initialized = True
    except Exception as e:
        logger.warning(f"Database table initialization notice: {e}")

    if not db_initialized:
        ensure_jwt_signing_secret(None)

    yield
    logger.info(f"Shutting down {settings.APP_NAME}.")


app = FastAPI(
    title=settings.APP_NAME,
    description="Production-ready Christian Matrimony REST API platform initially serving Bidar, Karnataka, India.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

# Strict CORS Configuration from settings (prevents arbitrary origin reflection with credentials)
allowed_origins = settings.CORS_ORIGINS if isinstance(settings.CORS_ORIGINS, list) else []
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Requested-With"],
)

# HTTP Anti-Leak & Security Headers Middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    return response

# Exception Handlers
app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, global_exception_handler)

# Top-level Health Check
app.include_router(health_router, prefix="", tags=["Health"])

# API v1 Router
app.include_router(api_v1_router, prefix=settings.API_V1_STR)

# Top-level Razorpay Standard Checkout Routes (/api/create-order, /api/verify-payment)
from backend.app.api.v1.subscriptions import router as subscriptions_router
app.include_router(subscriptions_router, prefix="/api", tags=["Razorpay Standard Checkout"])


@app.api_route("/media/{file_path:path}", methods=["GET", "HEAD"], tags=["Media"])
async def serve_media(file_path: str):
    from fastapi.responses import Response
    from backend.app.services.storage import get_storage_service

    storage = get_storage_service()
    content = storage.get_file(file_path)
    return Response(
        content=content,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "public, max-age=86400",
            "Access-Control-Allow-Origin": "*",
        },
    )


@app.get("/", tags=["Root"])
async def root():
    return {
        "app": settings.APP_NAME,
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
        "api_v1": settings.API_V1_STR,
    }
