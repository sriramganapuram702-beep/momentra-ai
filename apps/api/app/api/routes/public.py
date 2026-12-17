"""Public endpoints for subscription plans and support/contact submissions."""

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.saas import SubscriptionPlan, SupportRequest

router = APIRouter(prefix="/public", tags=["Public"])


class ContactCreateRequest(BaseModel):
    email: EmailStr
    subject: str = Field(min_length=3, max_length=220)
    category: str = Field(default="general", max_length=48)
    message: str = Field(min_length=10, max_length=4000)


@router.get("/plans")
def list_public_plans(db: Session = Depends(get_db)):
    plans = db.execute(
        select(SubscriptionPlan)
        .where(SubscriptionPlan.is_active.is_(True))
        .order_by(SubscriptionPlan.monthly_price_cents.asc())
    ).scalars().all()
    return {
        "plans": [
            {
                "id": p.id,
                "code": p.code,
                "name": p.name,
                "monthly_price_cents": p.monthly_price_cents,
                "annual_price_cents": p.annual_price_cents,
                "currency": p.currency,
                "max_events": p.max_events,
                "max_storage_bytes": p.max_storage_bytes,
                "max_photos_per_event": p.max_photos_per_event,
                "max_collaborators": p.max_collaborators,
                "custom_branding_enabled": p.custom_branding_enabled,
                "priority_processing_enabled": p.priority_processing_enabled,
                "features": p.features_json,
            }
            for p in plans
        ]
    }


@router.post("/contact", status_code=status.HTTP_201_CREATED)
def submit_contact_request(payload: ContactCreateRequest, db: Session = Depends(get_db)):
    record = SupportRequest(
        email=payload.email.lower().strip(),
        subject=payload.subject.strip(),
        category=payload.category.strip(),
        message=payload.message.strip(),
        status="open",
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {
        "id": record.id,
        "status": record.status,
        "message": "Your inquiry has been logged and assigned a ticket ID.",
    }
