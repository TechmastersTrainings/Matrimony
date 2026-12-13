from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
import secrets
import string
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session
import bcrypt

from backend.app.core.config import settings
from backend.app.core.logger import logger
from backend.app.models.enums import OtpType
from backend.app.models.user import OtpVerification
from backend.app.services.redis import get_redis_client


class IOtpService(ABC):
    """Abstract interface for OTP generation, delivery, and verification."""

    @abstractmethod
    async def send_otp(self, target: str, otp_type: OtpType, db: Session) -> Tuple[bool, str, Optional[str]]:
        """Generates, saves, and sends OTP. Returns (success, message, debug_otp_if_dev)."""
        pass

    @abstractmethod
    def verify_otp(self, target: str, code: str, otp_type: OtpType, db: Session) -> Tuple[bool, str]:
        """Verifies given OTP for target."""
        pass


class OtpServiceBase(IOtpService):
    """Base OTP implementation with DB / Redis verification logic."""

    def _generate_code(self, length: int = 6) -> str:
        is_prod = str(getattr(settings, "ENVIRONMENT", "production")).lower() == "production"
        if not is_prod and settings.OTP_TEST_MODE and settings.DEFAULT_TEST_OTP:
            has_live_provider = bool(
                settings.INDIAN_SMS_PROVIDER_API_KEY
                or getattr(settings, "FAST2SMS_API_KEY", None)
                or getattr(settings, "MSG91_AUTH_KEY", None)
                or getattr(settings, "TWILIO_AUTH_TOKEN", None)
                or (getattr(settings, "SMTP_USER", None) and getattr(settings, "SMTP_PASSWORD", None))
            )
            if not has_live_provider:
                return str(settings.DEFAULT_TEST_OTP)
        return "".join(secrets.choice(string.digits) for _ in range(length))

    def _hash_code(self, code: str) -> str:
        salt = bcrypt.gensalt(rounds=8)
        return bcrypt.hashpw(code.encode("utf-8"), salt).decode("utf-8")

    def _check_code(self, plain: str, hashed: str) -> bool:
        try:
            return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
        except Exception:
            return False

    async def send_otp(self, target: str, otp_type: OtpType, db: Session) -> Tuple[bool, str, Optional[str]]:
        ok, msg, debug_code, _channels = await self.send_otp_with_channels(target, otp_type, db)
        return ok, msg, debug_code

    async def send_otp_with_channels(
        self, target: str, otp_type: OtpType, db: Session
    ) -> Tuple[bool, str, Optional[str], List[str]]:
        target_clean = target.strip().lower()
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

        # DB-backed per-target rate limiting (stateless across load-balanced workers)
        window_start = now_utc - timedelta(minutes=15)
        recent_count = (
            db.query(OtpVerification)
            .filter(
                OtpVerification.target == target_clean,
                OtpVerification.otp_type == otp_type,
                OtpVerification.created_at >= window_start,
            )
            .count()
        )
        max_requests = 10 if str(getattr(settings, "ENVIRONMENT", "")).lower() != "production" else 5
        if recent_count >= max_requests:
            return False, "Too many OTP requests. Please wait a few minutes before requesting another code.", None, []

        # Invalidate old unused OTPs for this target and type
        db.query(OtpVerification).filter(
            OtpVerification.target == target_clean,
            OtpVerification.otp_type == otp_type,
            OtpVerification.is_used == False,
        ).update({"is_used": True})

        code = self._generate_code()
        hashed_code = self._hash_code(code)
        expires_at = now_utc + timedelta(minutes=settings.OTP_EXPIRE_MINUTES)

        otp_record = OtpVerification(
            target=target_clean,
            otp_code_hash=hashed_code,
            otp_type=otp_type,
            attempts=0,
            expires_at=expires_at,
            is_used=False,
        )
        db.add(otp_record)
        db.commit()

        # Also store in Redis cache if available
        redis_client = get_redis_client()
        if redis_client:
            try:
                redis_key = f"otp:{otp_type.value}:{target_clean}"
                redis_client.setex(redis_key, settings.OTP_EXPIRE_MINUTES * 60, hashed_code)
            except Exception as redis_err:
                logger.warning(f"Redis OTP cache notice: {redis_err}")

        # Never log plaintext OTP codes in production logs
        is_prod = str(getattr(settings, "ENVIRONMENT", "production")).lower() == "production"
        logger.info(f"OTP generated for target [{target_clean}] (Type: {otp_type.value})")

        # Deliver via Email (Registration) or Mobile SMS + Email (Login / Mobile Verification)
        channels = await self._deliver(target_clean, code, otp_type, db)
        delivered = len(channels) > 0 or (bool(settings.OTP_TEST_MODE) and not is_prod)
        debug_code = code if (not is_prod and bool(settings.OTP_TEST_MODE)) else None

        if delivered:
            channel_desc = ", ".join(channels) if channels else "test-mode"
            return True, f"OTP sent successfully via {channel_desc}.", debug_code, channels
        return False, "Failed to deliver external OTP. Check Gmail SMTP or SMS provider credentials.", None, []

    @abstractmethod
    async def _deliver(self, target: str, code: str, otp_type: OtpType, db: Optional[Session] = None) -> List[str]:
        pass

    def verify_otp(self, target: str, code: str, otp_type: OtpType, db: Session) -> Tuple[bool, str]:
        target_clean = target.strip().lower()
        code_clean = code.strip()

        # Fast path test bypass ONLY outside production when explicitly enabled
        is_prod = str(getattr(settings, "ENVIRONMENT", "production")).lower() == "production"
        if (
            not is_prod
            and settings.OTP_TEST_MODE
            and settings.DEFAULT_TEST_OTP
            and code_clean == str(settings.DEFAULT_TEST_OTP)
        ):
            logger.info(f"Test mode OTP matched for {target_clean}")
            return True, "OTP verified successfully."

        # Fetch latest active OTP
        record = (
            db.query(OtpVerification)
            .filter(
                OtpVerification.target == target_clean,
                OtpVerification.otp_type == otp_type,
                OtpVerification.is_used == False,
            )
            .order_by(OtpVerification.id.desc())
            .first()
        )

        if not record:
            return False, "No active OTP found. Please request a new one."

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        exp_val = getattr(record, "expires_at", None)
        if exp_val is not None:
            if hasattr(exp_val, "replace"):
                exp_val = exp_val.replace(tzinfo=None)
            if exp_val < now_utc:
                setattr(record, "is_used", True)
                db.commit()
                return False, "OTP has expired. Please request a new one."

        curr_attempts = int(getattr(record, "attempts", 0) or 0)
        if curr_attempts >= 5:
            setattr(record, "is_used", True)
            db.commit()
            return False, "Too many failed attempts. Please request a new OTP."

        otp_hash = str(record.otp_code_hash or "")
        if not self._check_code(code_clean, otp_hash):
            setattr(record, "attempts", curr_attempts + 1)
            db.commit()
            remaining = max(0, 5 - (curr_attempts + 1))
            return False, f"Invalid OTP code. {remaining} attempt(s) remaining."

        # Mark OTP as successfully used
        setattr(record, "is_used", True)
        db.commit()
        return True, "OTP verified successfully."


class MockOtpService(OtpServiceBase):
    """Multi-Channel OTP Service: Registration OTP via Gmail SMTP Email; Login OTP via Mobile SMS + Email."""

    async def _deliver(self, target: str, code: str, otp_type: OtpType, db: Optional[Session] = None) -> List[str]:
        delivered_channels: List[str] = []
        email_recipient: Optional[str] = None
        mobile_recipient: Optional[str] = None

        # Resolve user's email & mobile regardless of whether `target` is email or mobile
        if "@" in target:
            email_recipient = target
        elif target.replace("+91", "").strip().isdigit():
            mobile_recipient = target.replace("+91", "").strip()[-10:]

        if db is not None:
            from backend.app.models.user import User
            user_match = None
            if email_recipient:
                user_match = db.query(User).filter(User.email == email_recipient).first()
            elif mobile_recipient:
                user_match = db.query(User).filter(
                    (User.mobile_number == mobile_recipient) | (User.mobile_number.endswith(mobile_recipient))
                ).first()
            if user_match is not None:
                if not email_recipient and getattr(user_match, "email", None):
                    email_recipient = str(user_match.email).strip().lower()
                if not mobile_recipient and getattr(user_match, "mobile_number", None):
                    mobile_recipient = str(user_match.mobile_number).replace("+91", "").strip()[-10:]

        # 1. Email Delivery (Mandatory for REGISTRATION/EMAIL verification; backup/audit notification on LOGIN)
        if email_recipient:
            try:
                from backend.app.services.email import get_email_service
                email_svc = get_email_service()
                email_ok = await email_svc.send_otp_email(
                    to_email=email_recipient,
                    otp_code=code,
                    purpose=otp_type.value.replace("_", " ").title(),
                )
                if email_ok:
                    delivered_channels.append("email")
                    logger.info(f"[EMAIL OTP] Live OTP email delivered to {email_recipient}")
                else:
                    logger.warning(f"[EMAIL OTP] SMTP delivery returned False for {email_recipient}")
            except Exception as e:
                logger.warning(f"[EMAIL OTP] Delivery exception for {email_recipient}: {e}")

        # 2. Mobile SMS Delivery (Executed for LOGIN, VERIFY_MOBILE, PASSWORD_RESET)
        sms_types = {OtpType.LOGIN, OtpType.VERIFY_MOBILE, OtpType.PASSWORD_RESET}
        if otp_type in sms_types and mobile_recipient and mobile_recipient.isdigit():
            import httpx

            # Option A: MSG91 OTP Gateway (DLT compliant)
            msg91_key = getattr(settings, "MSG91_AUTH_KEY", None) or getattr(settings, "INDIAN_SMS_PROVIDER_API_KEY", None)
            msg91_template = getattr(settings, "MSG91_TEMPLATE_ID", None)
            if msg91_key:
                try:
                    msg91_url = f"https://control.msg91.com/api/v5/otp?mobile=91{mobile_recipient}&authkey={msg91_key}&otp={code}"
                    if msg91_template:
                        msg91_url += f"&template_id={msg91_template}"
                    async with httpx.AsyncClient(timeout=5.0) as client:
                        resp = await client.post(msg91_url, headers={"Content-Type": "application/json"})
                        resp_data = resp.json()
                        if resp.status_code == 200 and resp_data.get("type") == "success":
                            delivered_channels.append("sms_msg91")
                            logger.info(f"[SMS - MSG91] Live OTP sent to +91-******{mobile_recipient[-4:]}")
                        else:
                            logger.warning(f"[SMS - MSG91] Delivery failed ({resp.status_code}): {resp_data}")
                except Exception as msg91_err:
                    logger.warning(f"[SMS - MSG91] Delivery exception: {msg91_err}")

            # Option B: Fast2SMS OTP/DLT Gateway
            fast2sms_key = getattr(settings, "FAST2SMS_API_KEY", None)
            if fast2sms_key and fast2sms_key != msg91_key and "sms_msg91" not in delivered_channels:
                try:
                    fast2sms_url = f"https://www.fast2sms.com/dev/bulkV2?authorization={fast2sms_key}&variables_values={code}&route=otp&numbers={mobile_recipient}"
                    async with httpx.AsyncClient(timeout=5.0) as client:
                        resp = await client.get(fast2sms_url, headers={"User-Agent": "ShalomMatrimony/1.0"})
                        resp_data = resp.json()
                        if resp.status_code == 200 and resp_data.get("return") is True:
                            delivered_channels.append("sms_fast2sms")
                            logger.info(f"[SMS - Fast2SMS] Live SMS delivered to +91-******{mobile_recipient[-4:]}")
                        else:
                            logger.warning(f"[SMS - Fast2SMS] Delivery failed ({resp.status_code}): {resp_data}")
                except Exception as sms_err:
                    logger.warning(f"[SMS - Fast2SMS] Delivery exception: {sms_err}")

            # Option C: Twilio SMS Gateway
            twilio_sid = getattr(settings, "TWILIO_ACCOUNT_SID", None)
            twilio_token = getattr(settings, "TWILIO_AUTH_TOKEN", None)
            twilio_from = getattr(settings, "TWILIO_PHONE_NUMBER", None)
            if twilio_sid and twilio_token and twilio_from and not any(c.startswith("sms_") for c in delivered_channels):
                try:
                    twilio_url = f"https://api.twilio.com/2010-04-01/Accounts/{twilio_sid}/Messages.json"
                    msg_body = f"Your Shalom verification code is: {code}. Valid for 10 minutes. Do not share this OTP."
                    async with httpx.AsyncClient(timeout=5.0) as client:
                        resp = await client.post(
                            twilio_url,
                            data={"To": f"+91{mobile_recipient}", "From": twilio_from, "Body": msg_body},
                            auth=(twilio_sid, twilio_token),
                        )
                        if resp.status_code in (200, 201):
                            delivered_channels.append("sms_twilio")
                            logger.info(f"[SMS - Twilio] Live SMS sent to +91-******{mobile_recipient[-4:]}")
                        else:
                            logger.warning(f"[SMS - Twilio] Delivery failed ({resp.status_code}): {resp.text[:200]}")
                except Exception as twilio_err:
                    logger.warning(f"[SMS - Twilio] Delivery exception: {twilio_err}")

        logger.info(f"[OTP SERVICE] Target: {target} | Type: {otp_type.value} | Channels: {delivered_channels or ['none']}")
        return delivered_channels


class IndianSmsOtpService(MockOtpService):
    """Production Indian SMS Gateway OTP Service."""
    pass


def get_otp_service() -> IOtpService:
    """Returns appropriate OTP service based on environment."""
    return MockOtpService()
