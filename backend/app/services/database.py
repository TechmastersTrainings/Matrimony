import os
import re
from typing import Any, Dict, Generator, Optional, Tuple
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from backend.app.core.config import settings
from backend.app.core.logger import logger

Base = declarative_base()

_engine = None
_SessionFactory = None

def clean_db_url(raw_input: Optional[str]) -> Optional[str]:
    """Sanitizes raw database URL string against quotes, prefixes (like ServiceURI/Service URI:), newlines, and dialect incompatibilities."""
    if not raw_input:
        return None
    u = raw_input.strip().strip("'\x22`\u201c\u201d\u2018\u2019")
    if "DATABASE_URL=" in u:
        u = u.split("DATABASE_URL=", 1)[-1].strip().strip("'\x22`\u201c\u201d\u2018\u2019")
    # Strip any prefix like "Service URI:", "ServiceURI", etc. before the dialect scheme
    for marker in ["mysql+pymysql://", "mysql://", "postgresql+psycopg2://", "postgresql://", "postgres://"]:
        if marker in u:
            u = u[u.find(marker):]
            break
    # Remove any internal whitespace or newlines that might have been accidentally pasted
    u = re.sub(r"\s+", "", u)
    if u.startswith("mysql://"):
        u = u.replace("mysql://", "mysql+pymysql://", 1)
    elif u.startswith("postgres://"):
        u = u.replace("postgres://", "postgresql+psycopg2://", 1)
    elif u.startswith("postgresql://"):
        u = u.replace("postgresql://", "postgresql+psycopg2://", 1)
    if "://" not in u and ("@" in u or "aivencloud" in u):
        u = f"mysql+pymysql://{u}"
    if "mysql" in u and ("ssl-mode=" in u or "ssl_mode=" in u):
        u = re.sub(r"[?&]ssl[-_]mode=[^&]*", "", u, flags=re.IGNORECASE)
    if "postgresql" in u and "channel_binding=" in u:
        u = re.sub(r"[?&]channel_binding=[^&]*", "", u, flags=re.IGNORECASE)
        if "?" not in u and "&" in u:
            u = u.replace("&", "?", 1)

    try:
        parsed = make_url(u)
        if not parsed.drivername:
            return None
        return u
    except Exception:
        return None


_primary_db_diag = "Uninitialized"


def get_engine():
    global _engine, _SessionFactory, _primary_db_diag
    if _engine is not None:
        return _engine

    raw_url = (
        os.environ.get("DATABASE_URL")
        or os.environ.get("database_url")
        or (settings.get_database_url() if hasattr(settings, "get_database_url") else None)
        or getattr(settings, "DATABASE_URL", None)
    )
    db_url = clean_db_url(raw_url)
    if not db_url:
        _primary_db_diag = "DATABASE_URL is not set. Please configure DATABASE_URL for Neon Postgres or Managed SQL."
        logger.error(_primary_db_diag)
        raise RuntimeError("DATABASE_URL is required to connect to the database.")

    is_postgres = db_url.startswith("postgresql")
    connect_args: Dict[str, Any] = (
        {"sslmode": "require"}
        if is_postgres and "sslmode=" not in db_url
        else ({} if is_postgres else {"ssl": {"ssl_mode": "REQUIRED"}})
    )
    provider_label = "Neon Lakebase Postgres" if is_postgres else "Managed MySQL"
    _primary_db_diag = f"Configured as Persistent {provider_label}: {db_url.split('@')[-1] if '@' in db_url else 'database'}"

    try:
        _engine = create_engine(
            db_url,
            pool_pre_ping=True,
            pool_size=settings.DB_POOL_SIZE,
            max_overflow=settings.DB_MAX_OVERFLOW,
            pool_timeout=settings.DB_POOL_TIMEOUT,
            pool_recycle=settings.DB_POOL_RECYCLE,
            connect_args=connect_args,
        )
        with _engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        dialect = _engine.dialect.name
        _primary_db_diag = f"Connected to persistent {dialect} ({db_url.split('@')[-1] if '@' in db_url else 'database'})"
        logger.info(f"Database engine initialized successfully ({dialect}) connected to {provider_label}.")
    except Exception as e:
        err_msg = f"{type(e).__name__}: {str(e)}"
        _primary_db_diag = f"{provider_label} connection failed ({err_msg})."
        logger.error(f"Critical database connection error on {db_url}: {e}")
        raise RuntimeError(f"Could not connect to {provider_label} database: {e}")

    _SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=_engine)
    return _engine


def get_session_factory():
    global _SessionFactory
    raw_url = (
        os.environ.get("DATABASE_URL")
        or os.environ.get("database_url")
        or (settings.get_database_url() if hasattr(settings, "get_database_url") else None)
        or getattr(settings, "DATABASE_URL", None)
    )
    if not clean_db_url(raw_url):
        return None
    if _SessionFactory is None:
        get_engine()
    return _SessionFactory


def get_db() -> Generator[Optional[Session], None, None]:
    """FastAPI dependency for obtaining a database session."""
    factory = get_session_factory()
    if factory is None:
        yield None
        return

    session = factory()
    try:
        yield session
    finally:
        session.close()


def check_database_health() -> Tuple[bool, str]:
    """Checks database connectivity by executing a lightweight SELECT 1 query."""
    if not (os.environ.get("DATABASE_URL") or settings.get_database_url()):
        return False, "DATABASE_URL not configured"

    try:
        engine = get_engine()
        if engine is None:
            return False, "Failed to initialize engine"
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        dialect = engine.dialect.name
        return True, f"Database connected ({dialect}) [{_primary_db_diag}]"
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        return False, f"Database connection error: {str(e)}"


def ensure_postgres_schema_sync(engine) -> None:
    """Idempotently adds missing model columns to existing PostgreSQL tables to prevent schema drift crashes."""
    if not engine or engine.dialect.name != "postgresql":
        return
    additive_ddl = [
        "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS father_mobile VARCHAR(20);",
        "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS mother_mobile VARCHAR(20);",
        "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS brothers_count INTEGER DEFAULT 0;",
        "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS married_brothers_count INTEGER DEFAULT 0;",
        "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS sisters_count INTEGER DEFAULT 0;",
        "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS married_sisters_count INTEGER DEFAULT 0;",
        "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS about_family TEXT;",
        "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS diet VARCHAR(40) DEFAULT 'NON_VEGETARIAN';",
        "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS smoking VARCHAR(40) DEFAULT 'NO';",
        "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS drinking VARCHAR(40) DEFAULT 'NO';",
        "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS hobbies VARCHAR(255);",
        "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS rejection_reason TEXT;",
        "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS changes_requested_notes TEXT;",
        "ALTER TABLE profiles ADD COLUMN IF NOT EXISTS approved_data_snapshot JSONB;",
        "ALTER TABLE user_interests ADD COLUMN IF NOT EXISTS responded_at TIMESTAMP;",
        "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS message_text TEXT;",
        "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS is_read BOOLEAN NOT NULL DEFAULT FALSE;",
        "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS read_at TIMESTAMP;",
        "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS is_redacted BOOLEAN NOT NULL DEFAULT FALSE;",
        "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS redaction_reason VARCHAR(100);",
        "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS attachment_url VARCHAR(500);",
        "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS attachment_type VARCHAR(50);",
    ]
    with engine.begin() as conn:
        for stmt in additive_ddl:
            conn.execute(text(stmt))
