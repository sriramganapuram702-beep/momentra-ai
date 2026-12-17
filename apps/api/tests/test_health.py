"""Phase 1 foundation tests: health, readiness, DB seeding, and public endpoints."""

from fastapi.testclient import TestClient

from app.main import app


def test_health_and_readiness():
    with TestClient(app) as client:
        res = client.get("/api/v1/health")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["service"] == "MOMENTRA AI"

        ready = client.get("/api/v1/health/ready")
        assert ready.status_code == 200
        ready_body = ready.json()
        assert ready_body["status"] == "ready"
        assert ready_body["database"]["connected"] is True
        assert ready_body["database"]["registered_tables"] >= 23


def test_public_plans_and_contact():
    with TestClient(app) as client:
        plans_res = client.get("/api/v1/public/plans")
        assert plans_res.status_code == 200
        plans = plans_res.json()["plans"]
        assert len(plans) == 4
        assert [p["code"] for p in plans] == ["free", "starter", "professional", "business"]

        contact_res = client.post(
            "/api/v1/public/contact",
            json={
                "email": "studio@example.com",
                "subject": "Enterprise wedding season inquiry",
                "category": "sales",
                "message": "We shoot 40 weddings per year and want custom branding.",
            },
        )
        assert contact_res.status_code == 201
        assert contact_res.json()["status"] == "open"
