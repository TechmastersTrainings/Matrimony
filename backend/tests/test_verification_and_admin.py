import pytest
from fastapi import status


@pytest.fixture
def candidate_token(client):
    reg_payload = {
        "mobile_number": "9876543401",
        "email": "candidate_admin_test@example.com",
        "password": "Password123!",
        "first_name": "Elijah",
        "last_name": "Thomas",
        "gender": "MALE",
    }
    client.post("/api/v1/auth/register", json=reg_payload)
    verify_res = client.post(
        "/api/v1/auth/verify-otp",
        json={"target": "9876543401", "otp_code": "123456", "otp_type": "REGISTRATION"},
    )
    return verify_res.json()["access_token"]


def test_verification_status_and_admin_moderation(client, candidate_token, admin_headers):
    headers = {"Authorization": f"Bearer {candidate_token}"}

    # 1. Update Draft and Submit Profile
    step_payload = {
        "current_step": 6,
        "draft_data": {
            "denomination": "CSI",
            "church_name": "St. Paul's Church, Bidar",
            "highest_education": "Master of Divinity",
            "occupation_title": "Church Minister",
            "dob": "1994-08-20",
            "age": 32,
            "district": "Bidar",
            "state": "Karnataka",
        },
    }
    client.put("/api/v1/profile/draft", json=step_payload, headers=headers)
    submit_res = client.post("/api/v1/registration/submit", json={"confirmed": True}, headers=headers)
    assert submit_res.status_code == status.HTTP_200_OK

    # 2. Check Verification Status (Flagged for <5 photos initially)
    verif_res = client.get("/api/v1/verification/status", headers=headers)
    assert verif_res.status_code == status.HTTP_200_OK
    verif_data = verif_res.json()
    assert verif_data["status"] == "SUBMITTED"

    profile_id = verif_data["profile_id"]

    # Non-admin candidate must NEVER be able to call admin endpoints
    assert client.get("/api/v1/admin/profiles?status_filter=SUBMITTED", headers=headers).status_code == status.HTTP_403_FORBIDDEN
    assert client.post(f"/api/v1/admin/profiles/{profile_id}/approve", headers=headers).status_code == status.HTTP_403_FORBIDDEN

    # 3. Admin list profiles
    admin_profiles_res = client.get("/api/v1/admin/profiles?status_filter=SUBMITTED", headers=admin_headers)
    assert admin_profiles_res.status_code == status.HTTP_200_OK
    assert len(admin_profiles_res.json()["profiles"]) > 0

    # 4. Admin Request Changes
    req_changes_payload = {"notes": "Please upload 5 clear photos of the candidate."}
    req_changes_res = client.post(
        f"/api/v1/admin/profiles/{profile_id}/request-changes",
        json=req_changes_payload,
        headers=admin_headers,
    )
    assert req_changes_res.status_code == status.HTTP_200_OK
    assert req_changes_res.json()["status"] == "CHANGES_REQUIRED"

    # 5. Admin Approve Profile
    approve_res = client.post(f"/api/v1/admin/profiles/{profile_id}/approve", headers=admin_headers)
    assert approve_res.status_code == status.HTTP_200_OK
    assert approve_res.json()["status"] == "APPROVED"

    # 6. Verify Audit Logs Recorded
    audit_res = client.get("/api/v1/admin/audit-logs", headers=admin_headers)
    assert audit_res.status_code == status.HTTP_200_OK
    logs = audit_res.json()["logs"]
    assert len(logs) >= 2
    actions = [l["action"] for l in logs]
    assert "PROFILE_APPROVE" in actions


def test_unit_admin_bootstrap_never_uses_hardcoded_accounts(db_session, monkeypatch):
    """
    Given no ADMIN env vars or ADMIN_R2_KEY
    When seed_default_admin runs
    Then zero default/hardcoded admin accounts are inserted into the database.
    """
    from backend.app.core.config import settings
    from backend.app.main import seed_default_admin
    from backend.app.models.user import User
    from backend.app.models.enums import UserRole

    monkeypatch.setattr(settings, "ADMIN_EMAIL", None)
    monkeypatch.setattr(settings, "ADMIN_MOBILE", None)
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", None)
    monkeypatch.setattr(settings, "ADMIN_R2_KEY", None)

    before_count = db_session.query(User).filter(User.role == UserRole.SUPER_ADMIN).count()
    seed_default_admin(db_session)
    after_count = db_session.query(User).filter(User.role == UserRole.SUPER_ADMIN).count()
    assert after_count == before_count


def test_bdd_admin_bootstrap_from_render_env_and_r2(db_session, monkeypatch):
    """
    Scenario: Admin credentials supplied strictly via Render Env or Cloudflare R2
      Given ADMIN_R2_KEY points to a secure JSON config object in Cloudflare R2
      When seed_default_admin executes on worker startup
      Then Super Admin is provisioned once without overwriting on peer worker restarts.
    """
    import json
    from unittest.mock import MagicMock
    from backend.app.core.config import settings
    from backend.app.core.security import verify_password
    from backend.app.main import seed_default_admin
    from backend.app.models.user import User
    from backend.app.models.enums import UserRole
    from backend.app.services.storage import CloudflareR2StorageService

    r2_payload = json.dumps({
        "email": "ops-admin@shalomweddings.in",
        "mobile_number": "9988776655",
        "password": "R2ProvidedStrongPassword!2026",
    }).encode("utf-8")

    mock_r2 = MagicMock(spec=CloudflareR2StorageService)
    mock_r2.get_file.return_value = r2_payload

    monkeypatch.setattr(settings, "ADMIN_EMAIL", None)
    monkeypatch.setattr(settings, "ADMIN_MOBILE", None)
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", None)
    monkeypatch.setattr(settings, "ADMIN_R2_KEY", "private/admin-bootstrap.json")
    monkeypatch.setattr("backend.app.services.storage.get_storage_service", lambda: mock_r2)

    seed_default_admin(db_session)
    admin = db_session.query(User).filter(User.email == "ops-admin@shalomweddings.in").first()
    assert admin is not None
    assert admin.role == UserRole.SUPER_ADMIN
    assert verify_password("R2ProvidedStrongPassword!2026", admin.password_hash) is True


def test_bdd_non_admin_blocked_from_all_admin_write_endpoints(client, candidate_token):
    headers = {"Authorization": f"Bearer {candidate_token}"}
    assert client.put("/api/v1/admin/users/1/status", json={"status": "SUSPENDED"}, headers=headers).status_code == 403
    assert client.post("/api/v1/admin/profiles/1/reject", json={"reason": "test"}, headers=headers).status_code == 403
    assert client.delete("/api/v1/admin/profiles/1", headers=headers).status_code == 403
    assert client.post("/api/v1/admin/photos/1/moderate", json={"approved": True}, headers=headers).status_code == 403
    assert client.post("/api/v1/admin/settings", json={"key": "k", "value": "v"}, headers=headers).status_code == 403
