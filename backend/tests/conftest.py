import os
import sys
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Ensure root directory is on PYTHONPATH
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from backend.app.core.config import settings

# Prevent test imports from initializing live Sentry or external providers or live DB
settings.ENVIRONMENT = "test"
settings.SENTRY_DSN = None
os.environ.pop("DATABASE_URL", None)
settings.DATABASE_URL = None

from backend.app.core.security import create_access_token, hash_password
from backend.app.main import app
from backend.app.models import (
    AccountStatus,
    Denomination,
    Diet,
    FamilyStatus,
    FamilyValues,
    Gender,
    HabitStatus,
    MaritalStatus,
    OccupationType,
    OtpType,
    PhysicalStatus,
    Profile,
    ProfileCreatedBy,
    ProfileDraft,
    ProfileStatus,
    RefreshToken,
    User,
    UserRole,
)
from backend.app.services.database import Base, get_db

# Create SQLite in-memory test engine
TEST_DATABASE_URL = "sqlite:///:memory:"
test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    # Isolate unit/BDD tests completely from external SMS/SMTP/Sentry/Razorpay services
    settings.ENVIRONMENT = "test"
    settings.OTP_TEST_MODE = True
    settings.DEFAULT_TEST_OTP = "123456"
    settings.REQUIRE_LOGIN_OTP = False
    settings.ALLOW_PAYMENT_SIMULATION = True
    settings.RAZORPAY_KEY_ID = "rzp_test_unit"
    settings.RAZORPAY_KEY_SECRET = "unit_test_razorpay_secret_key"
    settings.MSG91_AUTH_KEY = None
    settings.FAST2SMS_API_KEY = None
    settings.INDIAN_SMS_PROVIDER_API_KEY = None
    settings.TWILIO_ACCOUNT_SID = None
    settings.TWILIO_AUTH_TOKEN = None
    settings.SMTP_PASSWORD = None
    settings.SENTRY_DSN = None
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def db_session():
    connection = test_engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)

    yield session

    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def admin_headers(db_session):
    admin = db_session.query(User).filter(User.email == "pytest-admin@test.local").first()
    if not admin:
        admin = User(
            email="pytest-admin@test.local",
            mobile_number="9900000001",
            password_hash=hash_password("UnitTestAdmin#2026!"),
            role=UserRole.SUPER_ADMIN,
            account_status=AccountStatus.ACTIVE,
            is_mobile_verified=True,
            is_email_verified=True,
        )
        db_session.add(admin)
        db_session.commit()
        db_session.refresh(admin)
    token = create_access_token(
        subject=admin.id,
        extra_claims={"role": admin.role.value, "email": admin.email},
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def test_settings():
    return settings
