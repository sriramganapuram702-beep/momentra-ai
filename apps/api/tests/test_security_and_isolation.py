"""Phase 8 & 9 security, RBAC, event isolation, payment guard, and super admin tests."""

import hashlib
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import SessionLocal
from app.main import app
from app.models.users import User
from app.services.pipeline import process_photo_job
from tests.test_end_to_end_pipeline import _make_synthetic_portrait_png, _otp_login


def test_event_isolation_and_rbac_and_admin_controls():
    img_bytes = _make_synthetic_portrait_png(seed=1)
    img_sha = hashlib.sha256(img_bytes).hexdigest()

    with (
        TestClient(app) as p1,
        TestClient(app) as p2,
        TestClient(app) as guest,
        TestClient(app) as admin_client,
    ):
        _otp_login(p1, "owner1@example.com", "photographer_auth", "Owner One")
        _otp_login(p2, "owner2@example.com", "photographer_auth", "Owner Two")
        _otp_login(guest, "isolation.guest@example.com", "attendee_auth", "Guest")

        # Create Event A (empty) and Event B (contains face photo)
        ev_a = p1.post("/api/v1/events", json={"title": "Event A", "category": "weddings"}).json()
        ev_b = p2.post("/api/v1/events", json={"title": "Event B", "category": "weddings"}).json()

        # Photographer 1 cannot access Photographer 2's Event B
        assert p1.get(f"/api/v1/events/{ev_b['id']}").status_code == 403
        assert p1.delete(f"/api/v1/events/{ev_b['id']}").status_code == 403

        # Upload portrait ONLY into Event B
        init_b = p2.post(
            f"/api/v1/photos/events/{ev_b['id']}/uploads/initiate",
            json={
                "files": [
                    {
                        "filename": "b_face.png",
                        "content_type": "image/png",
                        "file_size_bytes": len(img_bytes),
                        "file_hash_sha256": img_sha,
                    }
                ]
            },
        ).json()
        put_url = init_b["items"][0]["upload"]["url"].replace("http://localhost:8000", "")
        assert p2.put(put_url, content=img_bytes, headers={"Content-Type": "image/png"}).status_code == 200
        photo_b_id = init_b["items"][0]["photo_id"]
        with patch("app.api.routes.photos.enqueue_photo_processing", return_value="sync"):
            p2.post(
                f"/api/v1/photos/events/{ev_b['id']}/uploads/complete",
                json={"photo_ids": [photo_b_id]},
            )
        process_photo_job(photo_b_id)

        # Guest joins Event A and searches with same face -> MUST return 0 matches (strict event isolation)
        assert guest.post("/api/v1/attendees/events/join", json={"event_code": ev_a["public_code"]}).status_code == 200
        assert (
            guest.post(
                f"/api/v1/attendees/events/{ev_a['id']}/consent",
                json={"is_adult_confirmed": True, "consent_granted": True},
            ).status_code
            == 200
        )
        search_a = guest.post(
            f"/api/v1/attendees/events/{ev_a['id']}/search",
            files={"selfie": ("s.png", img_bytes, "image/png")},
        )
        assert search_a.status_code == 200
        assert search_a.json()["search_session"]["matches_found"] == 0

        # Collaborator RBAC: invite Owner Two to Event A as 'uploader'
        collab_res = p1.post(
            f"/api/v1/events/{ev_a['id']}/collaborators",
            json={"email": "owner2@example.com", "role_label": "uploader"},
        )
        assert collab_res.status_code == 201
        # Uploader CAN view Event A and initiate upload, CANNOT edit Event A settings or delete it
        assert p2.get(f"/api/v1/events/{ev_a['id']}").status_code == 200
        assert p2.patch(f"/api/v1/events/{ev_a['id']}", json={"title": "Hacked"}).status_code == 403

        # Paid subscription checkout never activates without payment keys/verification
        pay_res = p1.post(
            "/api/v1/photographers/subscriptions/checkout",
            json={"plan_code": "professional", "billing_cycle": "monthly"},
        )
        assert pay_res.status_code == 503
        assert pay_res.json()["error"]["code"] == "payment_provider_unconfigured"

        # Super Admin moderation: bootstrap admin user, login, suspend & restore Owner One
        with SessionLocal() as db:
            db.add(
                User(
                    email="super.admin@momentra.ai",
                    full_name="Root Admin",
                    role="super_admin",
                    status="active",
                    is_email_verified=True,
                )
            )
            db.commit()

        _otp_login(admin_client, "super.admin@momentra.ai", "admin_auth", "Root Admin")
        ov = admin_client.get("/api/v1/admin/overview")
        assert ov.status_code == 200
        assert ov.json()["events"]["total"] >= 2

        owner1_id = p1.get("/api/v1/auth/me").json()["user"]["id"]
        assert admin_client.post(f"/api/v1/admin/users/{owner1_id}/suspend").status_code == 200
        # Owner One's existing session is immediately revoked
        assert p1.get("/api/v1/auth/me").status_code == 401
        # Restore Owner One
        assert admin_client.post(f"/api/v1/admin/users/{owner1_id}/restore").status_code == 200
