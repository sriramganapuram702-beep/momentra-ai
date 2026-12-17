"""End-to-end backend tests covering Phases 3-8: events, bulk upload, AI matching, consent, downloads, and persistence."""

import hashlib
import io
import zipfile
from unittest.mock import patch

import cv2
import numpy as np
from fastapi.testclient import TestClient

from app.main import app
from app.services.pipeline import process_photo_job


def _make_synthetic_portrait_png(seed: int = 1) -> bytes:
    """Create a deterministic shaded portrait image detected by OpenCV Haar cascades."""
    img = np.full((320, 320, 3), 220, dtype=np.uint8)
    # Face oval + eye-socket shading + pupils + nose-bridge highlight + mouth
    cv2.ellipse(img, (160, 160), (75, 100), 0, 0, 360, (140, 165, 195), -1)
    cv2.ellipse(img, (130, 138), (20, 11), 0, 0, 360, (70, 82, 95), -1)
    cv2.ellipse(img, (190, 138), (20, 11), 0, 0, 360, (70, 82, 95), -1)
    cv2.circle(img, (130, 138), 6, (25, 25, 25), -1)
    cv2.circle(img, (190, 138), 6, (25, 25, 25), -1)
    cv2.rectangle(img, (153, 138), (167, 188), (175, 198, 220), -1)
    cv2.rectangle(img, (136, 208), (184, 220), (80, 90, 120), -1)
    img = cv2.GaussianBlur(img, (5, 5), 0)
    if seed != 1:
        cv2.rectangle(img, (15, 15), (45, 45), (seed * 30 % 255, 80, 140), -1)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def _otp_login(client: TestClient, email: str, purpose: str, full_name: str):
    captured: list[str] = []

    def fake_send(_rec: str, otp: str, _purpose: str) -> str:
        captured.append(otp)
        return "test"

    with patch("app.api.routes.auth.email_service.send_otp_email", side_effect=fake_send):
        r1 = client.post("/api/v1/auth/request-otp", json={"email": email, "purpose": purpose})
        assert r1.status_code == 200
        r2 = client.post(
            "/api/v1/auth/verify-otp",
            json={"email": email, "purpose": purpose, "otp": captured[0], "full_name": full_name},
        )
        assert r2.status_code == 200
        return r2.json()


def test_full_photographer_to_attendee_workflow():
    portrait_bytes = _make_synthetic_portrait_png(seed=1)
    portrait_sha = hashlib.sha256(portrait_bytes).hexdigest()

    # Use separate TestClients for photographer & attendee cookies
    with TestClient(app) as photo_client, TestClient(app) as guest_client, TestClient(app) as minor_client:
        # 1. Photographer authenticates and creates an event
        _otp_login(photo_client, "pro.e2e@example.com", "photographer_auth", "Pro Studio")
        ev_res = photo_client.post(
            "/api/v1/events",
            json={
                "title": "Winter Tech Summit 2026",
                "category": "conferences",
                "location": "Bengaluru",
                "allow_downloads": True,
                "allow_zip_downloads": True,
                "watermark_enabled": True,
                "watermark_text_override": "PRO STUDIO",
            },
        )
        assert ev_res.status_code == 201
        event = ev_res.json()
        event_id = event["id"]
        public_code = event["public_code"]

        # QR PNG generation
        qr_res = photo_client.get(f"/api/v1/events/{event_id}/qr")
        assert qr_res.status_code == 200
        assert qr_res.headers["content-type"] == "image/png"

        # 2. Bulk upload initiation + SHA-256 duplicate check
        init_res = photo_client.post(
            f"/api/v1/photos/events/{event_id}/uploads/initiate",
            json={
                "files": [
                    {
                        "filename": "keynote.png",
                        "content_type": "image/png",
                        "file_size_bytes": len(portrait_bytes),
                        "file_hash_sha256": portrait_sha,
                    },
                    {
                        "filename": "keynote_copy.png",
                        "content_type": "image/png",
                        "file_size_bytes": len(portrait_bytes),
                        "file_hash_sha256": portrait_sha,
                    },
                ]
            },
        )
        assert init_res.status_code == 200
        items = init_res.json()["items"]
        assert items[0]["is_duplicate"] is False
        assert items[1]["is_duplicate"] is True
        photo_id = items[0]["photo_id"]

        # Upload binary directly to signed local URL (strip base host for TestClient)
        upload_url = items[0]["upload"]["url"].replace("http://localhost:8000", "")
        put_res = photo_client.put(
            upload_url,
            content=portrait_bytes,
            headers={"Content-Type": "image/png"},
        )
        assert put_res.status_code == 200

        # Complete upload & run processing job synchronously for deterministic assertion
        with patch("app.api.routes.photos.enqueue_photo_processing", return_value="sync_test"):
            comp_res = photo_client.post(
                f"/api/v1/photos/events/{event_id}/uploads/complete",
                json={"photo_ids": [photo_id]},
            )
            assert comp_res.status_code == 200
        process_photo_job(photo_id)

        status_res = photo_client.get(f"/api/v1/photos/events/{event_id}/status")
        assert status_res.status_code == 200
        assert status_res.json()["completed"] == 1

        # 3. Minor (<18) attendee protection check
        _otp_login(minor_client, "minor.guest@example.com", "attendee_auth", "Young Guest")
        assert minor_client.post("/api/v1/attendees/events/join", json={"event_code": public_code}).status_code == 200
        minor_consent = minor_client.post(
            f"/api/v1/attendees/events/{event_id}/consent",
            json={"is_adult_confirmed": False, "consent_granted": True},
        )
        assert minor_consent.status_code == 200
        assert minor_consent.json()["biometric_eligible"] is False

        minor_search = minor_client.post(
            f"/api/v1/attendees/events/{event_id}/search",
            files={"selfie": ("selfie.png", portrait_bytes, "image/png")},
        )
        assert minor_search.status_code == 403
        assert minor_search.json()["error"]["code"] == "minor_biometric_prohibited"

        # Non-biometric browse alternative works for minors
        browse_res = minor_client.get(f"/api/v1/attendees/events/{event_id}/browse")
        assert browse_res.status_code == 200
        assert browse_res.json()["total"] == 1

        # 4. Adult attendee consented AI selfie search, favorite, single & ZIP download
        _otp_login(guest_client, "adult.guest@example.com", "attendee_auth", "Adult Guest")
        assert guest_client.post("/api/v1/attendees/events/join", json={"event_code": public_code}).status_code == 200
        adult_consent = guest_client.post(
            f"/api/v1/attendees/events/{event_id}/consent",
            json={"is_adult_confirmed": True, "consent_granted": True},
        )
        assert adult_consent.status_code == 200
        assert adult_consent.json()["biometric_eligible"] is True

        search_res = guest_client.post(
            f"/api/v1/attendees/events/{event_id}/search",
            files={"selfie": ("selfie.png", portrait_bytes, "image/png")},
        )
        assert search_res.status_code == 200
        search_data = search_res.json()
        assert search_data["search_session"]["temp_selfie_purged_at"] is not None
        assert search_data["search_session"]["matches_found"] >= 1
        assert search_data["matches"][0]["photo_id"] == photo_id

        # Favorite persistence
        assert guest_client.post(f"/api/v1/attendees/favorites/{photo_id}").status_code == 201
        gal_res = guest_client.get("/api/v1/attendees/gallery?favorites_only=true")
        assert gal_res.status_code == 200
        assert gal_res.json()["total"] == 1

        # Single watermarked download
        dl_res = guest_client.get(f"/api/v1/attendees/photos/{photo_id}/download")
        assert dl_res.status_code == 200
        assert len(dl_res.content) > 100

        # Batch ZIP download
        zip_res = guest_client.post(
            f"/api/v1/attendees/events/{event_id}/download-zip",
            json={"photo_ids": [photo_id]},
        )
        assert zip_res.status_code == 200
        assert zip_res.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(zip_res.content)) as zf:
            assert "keynote.png" in zf.namelist()

        # 5. Photographer dashboard reflects real DB metrics
        dash = photo_client.get("/api/v1/photographers/dashboard")
        assert dash.status_code == 200
        metrics = dash.json()["metrics"]
        assert metrics["total_events"] >= 1
        assert metrics["total_photos"] >= 1
        assert metrics["total_downloads"] >= 2
