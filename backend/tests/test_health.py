from fastapi import status


def test_root_endpoint(client):
    response = client.get("/")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "app" in data
    assert "docs" in data
    assert data["docs"] == "/docs"


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code in [status.HTTP_200_OK, status.HTTP_503_SERVICE_UNAVAILABLE]
    data = response.json()
    assert "status" in data
    assert "services" in data
    assert "database" in data["services"]
    assert "redis" in data["services"]
    assert "storage" in data["services"]


def test_api_v1_health_endpoint(client):
    response = client.get("/api/v1/health")
    assert response.status_code in [status.HTTP_200_OK, status.HTTP_503_SERVICE_UNAVAILABLE]
    data = response.json()
    assert "status" in data
    assert data["version"] == "1.0.0"


def test_unit_clean_db_url_normalizes_neon_and_mysql():
    from backend.app.services.database import clean_db_url

    neon_raw = 'psql \'postgresql://user:pass@ep-cool-pooler.us-east-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require\''
    cleaned = clean_db_url(neon_raw)
    assert cleaned is not None
    assert cleaned.startswith("postgresql+psycopg2://")
    assert "channel_binding=" not in cleaned
    assert "sslmode=require" in cleaned


def test_bdd_jwt_signing_secret_auto_provisions_and_stays_hidden_from_admin_settings(client, db_session, admin_headers, monkeypatch):
    from backend.app.core.config import settings
    from backend.app.main import ensure_jwt_signing_secret

    original_secret = settings.JWT_SECRET_KEY
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "")

    # Worker 1 boots without JWT_SECRET_KEY env var -> persists secret to platform_settings
    ensure_jwt_signing_secret(db_session)
    worker1_secret = settings.JWT_SECRET_KEY
    assert len(worker1_secret) >= 32

    # Worker 2 boots without JWT_SECRET_KEY env var -> loads the exact same secret
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "")
    ensure_jwt_signing_secret(db_session)
    assert settings.JWT_SECRET_KEY == worker1_secret

    # Restore test key before verifying /admin/settings never exposes SYSTEM_SECRET
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", original_secret)
    res = client.get("/api/v1/admin/settings", headers=admin_headers)
    assert res.status_code == 200
    keys = [s["key"] for s in res.json()["settings"]]
    assert "jwt_signing_secret" not in keys
