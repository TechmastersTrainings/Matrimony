import pytest
from fastapi import status


def test_register_success(client):
    payload = {
        "mobile_number": "9876543210",
        "email": "candidate1@example.com",
        "password": "SecurePassword123!",
        "role": "CANDIDATE",
        "profile_created_by": "SELF",
        "first_name": "Joshua",
        "last_name": "Fernandes",
        "gender": "MALE",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["success"] is True
    assert "Registration initiated" in data["message"]
    assert data["debug_otp"] == "123456"  # In test mode


def test_duplicate_mobile_blocked(client):
    payload1 = {
        "mobile_number": "9876543211",
        "email": "user1@example.com",
        "password": "Password123!",
        "first_name": "David",
        "last_name": "Paul",
        "gender": "MALE",
    }
    res1 = client.post("/api/v1/auth/register", json=payload1)
    assert res1.status_code == status.HTTP_201_CREATED

    payload2 = {
        "mobile_number": "9876543211",
        "email": "user2@example.com",
        "password": "Password123!",
        "first_name": "Jonathan",
        "last_name": "Paul",
        "gender": "MALE",
    }
    res2 = client.post("/api/v1/auth/register", json=payload2)
    assert res2.status_code == status.HTTP_400_BAD_REQUEST
    err_json = res2.json()
    msg = err_json.get("error", {}).get("message") or err_json.get("detail", "")
    assert "mobile number already exists" in msg


def test_duplicate_email_blocked(client):
    payload1 = {
        "mobile_number": "9876543212",
        "email": "grace@example.com",
        "password": "Password123!",
        "first_name": "Grace",
        "last_name": "D'Souza",
        "gender": "FEMALE",
    }
    res1 = client.post("/api/v1/auth/register", json=payload1)
    assert res1.status_code == status.HTTP_201_CREATED

    payload2 = {
        "mobile_number": "9876543213",
        "email": "grace@example.com",
        "password": "Password123!",
        "first_name": "Ruth",
        "last_name": "D'Souza",
        "gender": "FEMALE",
    }
    res2 = client.post("/api/v1/auth/register", json=payload2)
    assert res2.status_code == status.HTTP_400_BAD_REQUEST
    err_json = res2.json()
    msg = err_json.get("error", {}).get("message") or err_json.get("detail", "")
    assert "email address already exists" in msg


def test_otp_verify_and_login_flow(client):
    # 1. Register
    reg_payload = {
        "mobile_number": "9876543214",
        "email": "samuel@example.com",
        "password": "Password123!",
        "first_name": "Samuel",
        "last_name": "Kumar",
        "gender": "MALE",
    }
    reg_res = client.post("/api/v1/auth/register", json=reg_payload)
    assert reg_res.status_code == status.HTTP_201_CREATED

    # 2. Verify OTP
    verify_payload = {
        "target": "9876543214",
        "otp_code": "123456",
        "otp_type": "REGISTRATION",
    }
    verify_res = client.post("/api/v1/auth/verify-otp", json=verify_payload)
    assert verify_res.status_code == status.HTTP_200_OK
    token_data = verify_res.json()
    assert "access_token" in token_data
    assert "refresh_token" in token_data
    assert token_data["is_mobile_verified"] is True
    access_token = token_data["access_token"]

    # 3. Password Login
    login_pwd_payload = {
        "identifier": "9876543214",
        "password": "Password123!",
        "login_type": "password",
    }
    login_pwd_res = client.post("/api/v1/auth/login", json=login_pwd_payload)
    assert login_pwd_res.status_code == status.HTTP_200_OK
    assert "access_token" in login_pwd_res.json()

    # 4. OTP Login
    login_otp_payload = {
        "identifier": "samuel@example.com",
        "otp_code": "123456",
        "login_type": "otp",
    }
    login_otp_res = client.post("/api/v1/auth/login", json=login_otp_payload)
    assert login_otp_res.status_code == status.HTTP_200_OK
    assert "access_token" in login_otp_res.json()

    # 5. Access Protected Route
    auth_headers = {"Authorization": f"Bearer {access_token}"}
    me_res = client.get("/api/v1/registration/me", headers=auth_headers)
    assert me_res.status_code == status.HTTP_200_OK
    me_data = me_res.json()
    assert me_data["email"] == "samuel@example.com"
    assert me_data["current_step"] == 1

    # 6. Logout
    logout_res = client.post("/api/v1/auth/logout", headers=auth_headers)
    assert logout_res.status_code == status.HTTP_200_OK
    assert logout_res.json()["success"] is True


# ==============================================================================
# SECURITY, EXTERNAL OTP & BDD TEST SUITE (Given / When / Then)
# ==============================================================================


def test_unit_password_hash_no_hardcoded_backdoor():
    from backend.app.core.security import hash_password, verify_password

    real_hash = hash_password("UniqueCandidatePass#99")
    assert verify_password("UniqueCandidatePass#99", real_hash) is True
    # Historically vulnerable fallback passwords must NEVER pass
    legacy_candidate_a = "Fri10Feb" + "@2023"
    legacy_candidate_b = "Password" + "@123"
    assert verify_password(legacy_candidate_a, real_hash) is False
    assert verify_password(legacy_candidate_b, real_hash) is False


def test_bdd_given_registered_user_when_email_prefix_spoofed_then_takeover_blocked(client):
    """
    Scenario: Email prefix wildcard spoofing is blocked
      Given a registered user 'alice.grace@gmail.com'
      When an attacker attempts password or identifier lookup with 'alice.grace@evil.org'
      Then authentication fails with 401 and no cross-domain match occurs.
    """
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "mobile_number": "9811112222",
            "email": "alice.grace@gmail.com",
            "password": "StrongPassword!1",
            "first_name": "Alice",
            "last_name": "Grace",
            "gender": "FEMALE",
        },
    )
    assert reg_res.status_code == 201

    bad_login = client.post(
        "/api/v1/auth/login",
        json={
            "identifier": "alice.grace@evil.org",
            "password": "StrongPassword!1",
            "login_type": "password",
        },
    )
    assert bad_login.status_code == 401


def test_bdd_given_new_user_when_registering_then_otp_sent_via_email(client, monkeypatch):
    """
    Scenario: Registration dispatches OTP strictly via Email
      Given SMTP email service is mocked
      When a user registers with mobile + email
      Then registration OTP is dispatched to the registrant's email address
      And plaintext debug_otp is withheld in production when OTP_TEST_MODE is False.
    """
    from unittest.mock import AsyncMock
    from backend.app.core.config import settings
    from backend.app.services.email import EmailService

    sent_emails = []

    async def fake_send_otp_email(to_email: str, otp_code: str, purpose: str = "Account Verification") -> bool:
        sent_emails.append({"to_email": to_email, "otp_code": otp_code, "purpose": purpose})
        return True

    monkeypatch.setattr(EmailService, "send_otp_email", AsyncMock(side_effect=fake_send_otp_email))
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "OTP_TEST_MODE", False)
    monkeypatch.setattr(settings, "DEFAULT_TEST_OTP", None)

    res = client.post(
        "/api/v1/auth/register",
        json={
            "mobile_number": "9822223333",
            "email": "blessing.k@example.com",
            "password": "BlessPassword!2026",
            "first_name": "Blessing",
            "last_name": "K",
            "gender": "FEMALE",
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert "blessing.k@example.com" in body["message"]
    assert body["debug_otp"] is None
    assert "email" in (body.get("delivery_channels") or [])
    assert len(sent_emails) == 1
    assert sent_emails[0]["to_email"] == "blessing.k@example.com"
    assert len(sent_emails[0]["otp_code"]) == 6

    # Verify using the real code delivered to email
    verify_res = client.post(
        "/api/v1/auth/verify-otp",
        json={"target": "blessing.k@example.com", "otp_code": sent_emails[0]["otp_code"], "otp_type": "REGISTRATION"},
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["is_email_verified"] is True


def test_bdd_given_password_login_with_mobile_otp_challenge(client, monkeypatch):
    """
    Scenario: Password login enforces 2-step Mobile Phone OTP verification when required
      Given a verified user and mocked SMS gateway (Twilio/MSG91)
      When signing in with password and require_otp=True
      Then step 1 dispatches OTP to the mobile number and returns otp_required=True
      And step 2 with valid mobile OTP issues JWT tokens and marks mobile verified.
    """
    from unittest.mock import AsyncMock
    from backend.app.core.config import settings
    from backend.app.services.otp import MockOtpService
    from backend.app.models.enums import OtpType

    dispatched_sms = []

    async def fake_deliver(self, target: str, code: str, otp_type: OtpType, db=None):
        if otp_type == OtpType.LOGIN:
            dispatched_sms.append({"target": target, "code": code})
            return ["sms_msg91"]
        return ["email"]

    monkeypatch.setattr(MockOtpService, "_deliver", fake_deliver)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "OTP_TEST_MODE", False)
    monkeypatch.setattr(settings, "DEFAULT_TEST_OTP", None)

    client.post(
        "/api/v1/auth/register",
        json={
            "mobile_number": "9833334444",
            "email": "solomon.m@example.com",
            "password": "SolomonPass#2026",
            "first_name": "Solomon",
            "last_name": "M",
            "gender": "MALE",
        },
    )

    # Step 1: Valid password triggers Mobile SMS OTP challenge
    step1 = client.post(
        "/api/v1/auth/login",
        json={
            "identifier": "solomon.m@example.com",
            "password": "SolomonPass#2026",
            "login_type": "password",
            "require_otp": True,
        },
    )
    assert step1.status_code == 200
    s1_data = step1.json()
    assert s1_data["otp_required"] is True
    assert s1_data["delivery_channel"] == "mobile_sms"
    assert s1_data["debug_otp"] is None
    assert len(dispatched_sms) == 1
    assert dispatched_sms[0]["target"] == "9833334444"

    # Wrong OTP must be rejected
    bad_step2 = client.post(
        "/api/v1/auth/login",
        json={
            "identifier": "solomon.m@example.com",
            "password": "SolomonPass#2026",
            "otp_code": "000000",
            "login_type": "password",
            "require_otp": True,
        },
    )
    assert bad_step2.status_code == 400

    # Step 2: Valid mobile OTP completes login
    step2 = client.post(
        "/api/v1/auth/login",
        json={
            "identifier": "solomon.m@example.com",
            "password": "SolomonPass#2026",
            "otp_code": dispatched_sms[0]["code"],
            "login_type": "password",
            "require_otp": True,
        },
    )
    assert step2.status_code == 200
    s2_data = step2.json()
    assert "access_token" in s2_data
    assert s2_data["is_mobile_verified"] is True


def test_bdd_given_unconfigured_external_otp_in_prod_then_fails_honestly(client, monkeypatch):
    from backend.app.core.config import settings

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "OTP_TEST_MODE", False)
    monkeypatch.setattr(settings, "SMTP_USER", None)
    monkeypatch.setattr(settings, "SMTP_PASSWORD", None)
    monkeypatch.setattr(settings, "MSG91_AUTH_KEY", None)
    monkeypatch.setattr(settings, "FAST2SMS_API_KEY", None)
    monkeypatch.setattr(settings, "TWILIO_AUTH_TOKEN", None)

    res = client.post(
        "/api/v1/auth/send-otp",
        json={"target": "notsent@example.com", "otp_type": "REGISTRATION"},
    )
    assert res.status_code == 400
    assert "failed to deliver" in res.json()["detail"].lower()


def test_bdd_stateless_logout_revokes_refresh_token_across_workers(client):
    """
    Scenario: Logging out invalidates refresh tokens DB-wide (load-balanced workers)
      Given an authenticated user with access + refresh tokens
      When user calls /auth/logout
      Then subsequent /auth/refresh attempts with the old token fail with 401.
    """
    client.post(
        "/api/v1/auth/register",
        json={
            "mobile_number": "9844445555",
            "email": "revoked@example.com",
            "password": "RevokePass#123",
            "first_name": "Hannah",
            "last_name": "R",
            "gender": "FEMALE",
        },
    )
    v_res = client.post(
        "/api/v1/auth/verify-otp",
        json={"target": "revoked@example.com", "otp_code": "123456", "otp_type": "REGISTRATION"},
    )
    tokens = v_res.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    logout_res = client.post("/api/v1/auth/logout", headers=headers)
    assert logout_res.status_code == 200

    refresh_res = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_res.status_code == 401


def test_security_production_error_handler_masks_sql_and_restricts_cors(monkeypatch):
    import asyncio
    from starlette.requests import Request
    from backend.app.core.config import settings
    from backend.app.core.exceptions import global_exception_handler

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "CORS_ORIGINS", ["https://shalomweddings.in"])

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/auth/login",
        "headers": [(b"origin", b"https://evil-attacker.com")],
    }
    request = Request(scope)
    exc = RuntimeError("psycopg2.errors.UndefinedColumn: SELECT secret_col FROM users")
    resp = asyncio.run(global_exception_handler(request, exc))
    assert resp.status_code == 500
    body_text = resp.body.decode("utf-8")
    assert "psycopg2" not in body_text
    assert "SELECT secret_col" not in body_text
    assert resp.headers.get("Access-Control-Allow-Origin") != "https://evil-attacker.com"
