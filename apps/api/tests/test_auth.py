"""Phase 2 authentication & persistence tests (real OTP lifecycle, DB persistence, RBAC)."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import SessionLocal
from app.main import app
from app.models.users import OTPVerification, User


def test_photographer_otp_lifecycle_and_data_persistence():
    captured_otps: list[str] = []

    def fake_send(_recipient: str, otp: str, _purpose: str) -> str:
        captured_otps.append(otp)
        return "test_capture"

    email = "studio.persist@example.com"
    with patch("app.api.routes.auth.email_service.send_otp_email", side_effect=fake_send):
        with TestClient(app) as client:
            # 1. Request OTP
            res = client.post(
                "/api/v1/auth/request-otp",
                json={"email": email, "purpose": "photographer_auth"},
            )
            assert res.status_code == 200
            assert "otp" not in res.json()
            assert len(captured_otps) == 1
            first_otp = captured_otps[0]
            assert len(first_otp) == 6 and first_otp.isdigit()

            # 2. Immediate resend blocked by 60s cooldown
            cooldown_res = client.post(
                "/api/v1/auth/resend-otp",
                json={"email": email, "purpose": "photographer_auth"},
            )
            assert cooldown_res.status_code == 429
            assert cooldown_res.json()["error"]["code"] == "otp_cooldown_active"

            # 3. Wrong OTP increments attempts
            wrong_res = client.post(
                "/api/v1/auth/verify-otp",
                json={"email": email, "purpose": "photographer_auth", "otp": "000000" if first_otp != "000000" else "999999"},
            )
            assert wrong_res.status_code == 401
            assert wrong_res.json()["error"]["details"]["attempts_remaining"] == 4

            # 4. Valid OTP creates persistent user, profile, subscription & cookie
            verify_res = client.post(
                "/api/v1/auth/verify-otp",
                json={
                    "email": email,
                    "purpose": "photographer_auth",
                    "otp": first_otp,
                    "full_name": "Aarav Studio",
                    "studio_name": "Aarav Weddings",
                },
            )
            assert verify_res.status_code == 200
            data = verify_res.json()
            user_id = data["user"]["id"]
            assert data["user"]["role"] == "photographer"
            assert data["photographer_profile"]["studio_name"] == "Aarav Weddings"
            assert data["subscription"]["plan"]["code"] == "free"

            # 5. Reusing consumed OTP fails
            reuse_res = client.post(
                "/api/v1/auth/verify-otp",
                json={"email": email, "purpose": "photographer_auth", "otp": first_otp},
            )
            assert reuse_res.status_code == 400

            # 6. Authenticated /me & profile update works via cookie
            me_res = client.get("/api/v1/auth/me")
            assert me_res.status_code == 200
            assert me_res.json()["user"]["id"] == user_id
            prof_res = client.patch(
                "/api/v1/auth/profile",
                json={"full_name": "Aarav Updated", "bio": "Luxury wedding collective"},
            )
            assert prof_res.status_code == 200
            assert prof_res.json()["user"]["full_name"] == "Aarav Updated"
            assert prof_res.json()["photographer_profile"]["bio"] == "Luxury wedding collective"

            # 7. Role mismatch blocked (cannot sign into attendee_auth with photographer email)
            mismatch_res = client.post(
                "/api/v1/auth/request-otp",
                json={"email": email, "purpose": "attendee_auth"},
            )
            assert mismatch_res.status_code == 200
            second_otp = captured_otps[-1]
            mismatch_verify = client.post(
                "/api/v1/auth/verify-otp",
                json={"email": email, "purpose": "attendee_auth", "otp": second_otp},
            )
            assert mismatch_verify.status_code == 403
            assert mismatch_verify.json()["error"]["code"] == "role_mismatch"

            # 8. Logout revokes session
            logout_res = client.post("/api/v1/auth/logout")
            assert logout_res.status_code == 200
            after_logout = client.get("/api/v1/auth/me")
            assert after_logout.status_code == 401

            # 9. Re-login after bypassing cooldown restores exact same user & studio data
            with SessionLocal() as db:
                for row in db.execute(select(OTPVerification).where(OTPVerification.email == email)).scalars():
                    row.resend_available_at = datetime.now(timezone.utc) - timedelta(seconds=5)
                db.commit()

            relogin_req = client.post(
                "/api/v1/auth/request-otp",
                json={"email": email, "purpose": "photographer_auth"},
            )
            assert relogin_req.status_code == 200
            relogin_otp = captured_otps[-1]

            relogin_verify = client.post(
                "/api/v1/auth/verify-otp",
                json={"email": email, "purpose": "photographer_auth", "otp": relogin_otp},
            )
            assert relogin_verify.status_code == 200
            relogin_data = relogin_verify.json()
            assert relogin_data["user"]["id"] == user_id
            assert relogin_data["user"]["full_name"] == "Aarav Updated"
            assert relogin_data["photographer_profile"]["studio_name"] == "Aarav Weddings"
            assert relogin_data["photographer_profile"]["bio"] == "Luxury wedding collective"

            # 10. Account deletion revokes session and prevents further access
            del_res = client.delete("/api/v1/auth/account")
            assert del_res.status_code == 200
            assert client.get("/api/v1/auth/me").status_code == 401


def test_otp_expiry_rejected():
    captured: list[str] = []

    def fake_send(_recipient: str, otp: str, _purpose: str) -> str:
        captured.append(otp)
        return "test_capture"

    email = "expired.guest@example.com"
    with patch("app.api.routes.auth.email_service.send_otp_email", side_effect=fake_send):
        with TestClient(app) as client:
            res = client.post(
                "/api/v1/auth/request-otp",
                json={"email": email, "purpose": "attendee_auth"},
            )
            assert res.status_code == 200
            otp = captured[0]

            with SessionLocal() as db:
                rec = db.execute(
                    select(OTPVerification).where(OTPVerification.email == email)
                ).scalar_one()
                rec.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
                db.commit()

            verify = client.post(
                "/api/v1/auth/verify-otp",
                json={"email": email, "purpose": "attendee_auth", "otp": otp},
            )
            assert verify.status_code == 400
            assert verify.json()["error"]["code"] == "otp_expired"
