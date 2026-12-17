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
        "max_events": 2,
        "max_storage_bytes": 2 * 1024 * 1024 * 1024,  # 2 GB
        "max_photos_per_event": 300,
        "max_collaborators": 0,
        "custom_branding_enabled": False,
        "priority_processing_enabled": False,
        "features_json": [
            "Up to 2 active events",
            "2 GB cloud media storage",
            "Standard AI face indexing",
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
        "max_events": 12,
        "max_storage_bytes": 50 * 1024 * 1024 * 1024,  # 50 GB
        "max_photos_per_event": 3000,
        "max_collaborators": 2,
        "custom_branding_enabled": True,
        "priority_processing_enabled": False,
        "features_json": [
            "Up to 12 active events",
            "50 GB cloud media storage",
            "Custom studio logo & watermark",
            "Bulk drag-and-drop uploads",
            "2 event collaborators",
        ],
    },
    {
        "code": "professional",
        "name": "Professional",
        "monthly_price_cents": 7900,
        "annual_price_cents": 79000,
        "currency": "USD",
        "max_events": 50,
        "max_storage_bytes": 250 * 1024 * 1024 * 1024,  # 250 GB
        "max_photos_per_event": 15000,
        "max_collaborators": 8,
        "custom_branding_enabled": True,
        "priority_processing_enabled": True,
        "features_json": [
            "Up to 50 active events",
            "250 GB cloud media storage",
            "Priority AI queue processing",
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
        "max_storage_bytes": 1024 * 1024 * 1024 * 1024,  # 1 TB
        "max_photos_per_event": 50000,
        "max_collaborators": 50,
        "custom_branding_enabled": True,
        "priority_processing_enabled": True,
        "features_json": [
            "500+ events & multi-photographer orgs",
            "1 TB cloud media storage",
            "Dedicated priority AI workers",
            "Extended audit & revenue analytics",
            "Up to 50 collaborators per event",
        ],
    },
]


def ensure_seed_data(db: Session) -> None:
    """Seed default subscription plans and optional super admin if absent."""
    existing_codes = {
        row[0] for row in db.execute(select(SubscriptionPlan.code)).all()
    }
    for plan_data in DEFAULT_PLANS:
        if plan_data["code"] not in existing_codes:
            db.add(SubscriptionPlan(**plan_data))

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
