"""Idempotent database seed for subscription plans and optional initial super admin."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.saas import SubscriptionPlan
from app.models.users import User

DEFAULT_PLANS = [
    {
        "code": "free",
        "name": "Free",
        "monthly_price_cents": 0,
        "annual_price_cents": 0,
        "currency": "USD",
        "max_events": 5,
        "max_storage_bytes": 25 * 1024 * 1024 * 1024,  # 25 GB
        "max_photos_per_event": 3500,
        "max_collaborators": 0,
        "custom_branding_enabled": False,
        "priority_processing_enabled": False,
        "features_json": [
            "Up to 5 active events",
            "25 GB cloud media storage",
            "Up to 3,500 photos per event (100 MB/photo)",
            "Event QR code & Event ID",
            "Attendee OTP & consent flow",
        ],
    },
    {
        "code": "starter",
        "name": "Starter",
        "monthly_price_cents": 2900,
        "annual_price_cents": 29000,
        "currency": "USD",
        "max_events": 20,
        "max_storage_bytes": 100 * 1024 * 1024 * 1024,  # 100 GB
        "max_photos_per_event": 10000,
        "max_collaborators": 2,
        "custom_branding_enabled": True,
        "priority_processing_enabled": False,
        "features_json": [
            "Up to 20 active events",
            "100 GB cloud media storage",
            "Up to 10,000 photos per event (100 MB/photo)",
            "Custom studio logo & watermark",
            "2 event collaborators",
        ],
    },
    {
        "code": "professional",
        "name": "Professional",
        "monthly_price_cents": 7900,
        "annual_price_cents": 79000,
        "currency": "USD",
        "max_events": 75,
        "max_storage_bytes": 500 * 1024 * 1024 * 1024,  # 500 GB
        "max_photos_per_event": 25000,
        "max_collaborators": 8,
        "custom_branding_enabled": True,
        "priority_processing_enabled": True,
        "features_json": [
            "Up to 75 active events",
            "500 GB cloud media storage",
            "Up to 25,000 photos per event",
            "Full event analytics & ZIP delivery",
            "Up to 8 team collaborators",
        ],
    },
    {
        "code": "business",
        "name": "Business",
        "monthly_price_cents": 19900,
        "annual_price_cents": 199000,
        "currency": "USD",
        "max_events": 500,
        "max_storage_bytes": 2 * 1024 * 1024 * 1024 * 1024,  # 2 TB
        "max_photos_per_event": 100000,
        "max_collaborators": 50,
        "custom_branding_enabled": True,
        "priority_processing_enabled": True,
        "features_json": [
            "500+ events & multi-photographer orgs",
            "2 TB cloud media storage",
            "Up to 100,000 photos per event",
            "Extended audit & revenue analytics",
            "Up to 50 collaborators per event",
        ],
    },
]


def ensure_seed_data(db: Session) -> None:
    """Seed default subscription plans and upgrade baseline plan quotas when increased."""
    existing_plans = {
        plan.code: plan
        for plan in db.execute(select(SubscriptionPlan)).scalars().all()
    }
    for plan_data in DEFAULT_PLANS:
        existing = existing_plans.get(plan_data["code"])
        if existing is None:
            db.add(SubscriptionPlan(**plan_data))
        else:
            changed = False
            for field in ("max_events", "max_storage_bytes", "max_photos_per_event"):
                if getattr(existing, field) < plan_data[field]:
                    setattr(existing, field, plan_data[field])
                    changed = True
            if changed:
                existing.features_json = plan_data["features_json"]

    settings = get_settings()
    admin_email = settings.initial_super_admin_email.strip().lower()
    if admin_email:
        existing_admin = db.execute(
            select(User).where(User.email == admin_email)
        ).scalar_one_or_none()
        if existing_admin is None:
            db.add(
                User(
                    email=admin_email,
                    full_name="Platform Super Admin",
                    role="super_admin",
                    status="active",
                    is_email_verified=True,
                    is_adult_declared=True,
                )
            )
    db.commit()
