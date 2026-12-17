"""Photographer dashboard, analytics, branding, notifications, and verified SaaS billing routes."""

import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.models.events import Event, EventMembership
from app.models.saas import (
    ActivityLog,
    Notification,
    Payment,
    Subscription,
    SubscriptionPlan,
)
from app.models.users import PhotographerProfile, User

router = APIRouter(prefix="/photographers", tags=["Photographers"])


class BrandingUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    studio_name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    bio: Optional[str] = Field(default=None, max_length=2000)
    website_url: Optional[str] = Field(default=None, max_length=500)
    brand_primary_color: Optional[str] = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    watermark_text: Optional[str] = Field(default=None, max_length=120)
    watermark_opacity: Optional[int] = Field(default=None, ge=10, le=95)
    watermark_position: Optional[str] = None


class CheckoutRequest(BaseModel):
    plan_code: str
    billing_cycle: str = Field(default="monthly")  # monthly | annual


class VerifyPaymentRequest(BaseModel):
    payment_id: str
    provider_payment_id: str
    provider_order_id: Optional[str] = None
    signature: Optional[str] = None


@router.get("/dashboard")
def get_dashboard_overview(
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    profile = db.execute(
        select(PhotographerProfile).where(PhotographerProfile.user_id == user.id)
    ).scalar_one_or_none()

    events = db.execute(
        select(Event)
        .where(Event.owner_id == user.id, Event.deleted_at.is_(None))
        .order_by(desc(Event.created_at))
    ).scalars().all()

    sub = db.execute(
        select(Subscription)
        .where(Subscription.user_id == user.id, Subscription.status == "active")
        .order_by(desc(Subscription.created_at))
        .limit(1)
    ).scalar_one_or_none()
    plan = (
        db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id)).scalar_one_or_none()
        if sub
        else None
    )

    recent_activity = db.execute(
        select(ActivityLog)
        .where(ActivityLog.actor_user_id == user.id)
        .order_by(desc(ActivityLog.created_at))
        .limit(12)
    ).scalars().all()

    unread_notifications = db.execute(
        select(func.count(Notification.id)).where(
            Notification.user_id == user.id, Notification.is_read.is_(False)
        )
    ).scalar_one()

    return {
        "metrics": {
            "total_events": len(events),
            "active_events": sum(1 for e in events if e.status == "active"),
            "total_photos": sum(e.total_photos for e in events),
            "processed_photos": sum(e.processed_photos for e in events),
            "total_faces": sum(e.total_faces for e in events),
            "total_searches": sum(e.total_searches for e in events),
            "total_downloads": sum(e.total_downloads for e in events),
            "storage_used_bytes": profile.storage_used_bytes if profile else 0,
            "storage_limit_bytes": plan.max_storage_bytes if plan else 2 * 1024**3,
            "max_events_limit": plan.max_events if plan else 2,
            "unread_notifications": unread_notifications,
        },
        "recent_events": [
            {
                "id": e.id,
                "public_code": e.public_code,
                "title": e.title,
                "category": e.category,
                "status": e.status,
                "total_photos": e.total_photos,
                "processed_photos": e.processed_photos,
                "total_faces": e.total_faces,
                "total_searches": e.total_searches,
                "total_downloads": e.total_downloads,
                "created_at": e.created_at.isoformat(),
            }
            for e in events[:6]
        ],
        "recent_activity": [
            {
                "id": a.id,
                "action": a.action,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "metadata": a.metadata_json,
                "created_at": a.created_at.isoformat(),
            }
            for a in recent_activity
        ],
    }


@router.get("/analytics")
def get_photographer_analytics(
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    events = db.execute(
        select(Event)
        .where(Event.owner_id == user.id, Event.deleted_at.is_(None))
        .order_by(desc(Event.created_at))
    ).scalars().all()

    breakdown = []
    for e in events:
        members = db.execute(
            select(func.count(EventMembership.id)).where(EventMembership.event_id == e.id)
        ).scalar_one()
        breakdown.append(
            {
                "event_id": e.id,
                "title": e.title,
                "public_code": e.public_code,
                "category": e.category,
                "photos": e.total_photos,
                "processed_photos": e.processed_photos,
                "faces": e.total_faces,
                "attendees_joined": members,
                "searches": e.total_searches,
                "downloads": e.total_downloads,
            }
        )
    return {"events_analytics": breakdown}


@router.patch("/branding")
def update_branding(
    payload: BrandingUpdateRequest,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()

    profile = db.execute(
        select(PhotographerProfile).where(PhotographerProfile.user_id == user.id)
    ).scalar_one_or_none()
    if profile is None:
        raise AppError("Photographer profile not found", status_code=404, code="profile_not_found")

    if payload.watermark_position is not None and payload.watermark_position not in {
        "bottom_right",
        "bottom_left",
        "center",
        "tiled",
    }:
        raise AppError("Invalid watermark position", status_code=400, code="invalid_position")

    for field in (
        "studio_name",
        "bio",
        "website_url",
        "brand_primary_color",
        "watermark_text",
        "watermark_opacity",
        "watermark_position",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(profile, field, val.strip() if isinstance(val, str) else val)

    db.commit()
    db.refresh(profile)
    return {
        "studio_name": profile.studio_name,
        "bio": profile.bio,
        "website_url": profile.website_url,
        "brand_primary_color": profile.brand_primary_color,
        "watermark_text": profile.watermark_text,
        "watermark_opacity": profile.watermark_opacity,
        "watermark_position": profile.watermark_position,
    }


@router.get("/notifications")
def list_notifications(
    user: User = Depends(require_roles("photographer", "super_admin", "attendee")),
    db: Session = Depends(get_db),
):
    items = db.execute(
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(desc(Notification.created_at))
        .limit(30)
    ).scalars().all()
    return {
        "notifications": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "category": n.category,
                "action_url": n.action_url,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
            }
            for n in items
        ]
    }


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    user: User = Depends(require_roles("photographer", "super_admin", "attendee")),
    db: Session = Depends(get_db),
):
    notif = db.execute(
        select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id)
    ).scalar_one_or_none()
    if notif is not None:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        db.commit()
    return {"read": True}


@router.get("/billing")
def get_billing_summary(
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    sub = db.execute(
        select(Subscription)
        .where(Subscription.user_id == user.id)
        .order_by(desc(Subscription.created_at))
        .limit(1)
    ).scalar_one_or_none()
    plan = (
        db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id)).scalar_one_or_none()
        if sub
        else None
    )
    payments = db.execute(
        select(Payment).where(Payment.user_id == user.id).order_by(desc(Payment.created_at)).limit(25)
    ).scalars().all()

    return {
        "subscription": {
            "id": sub.id,
            "status": sub.status,
            "billing_cycle": sub.billing_cycle,
            "provider": sub.provider,
            "current_period_start": sub.current_period_start.isoformat(),
            "current_period_end": sub.current_period_end.isoformat() if sub.current_period_end else None,
            "plan": {
                "code": plan.code,
                "name": plan.name,
                "monthly_price_cents": plan.monthly_price_cents,
                "annual_price_cents": plan.annual_price_cents,
            }
            if plan
            else None,
        }
        if sub
        else None,
        "payments": [
            {
                "id": p.id,
                "provider": p.provider,
                "provider_payment_id": p.provider_payment_id,
                "amount_cents": p.amount_cents,
                "currency": p.currency,
                "status": p.status,
                "verified_at": p.verified_at.isoformat() if p.verified_at else None,
                "created_at": p.created_at.isoformat(),
            }
            for p in payments
        ],
    }


@router.post("/subscriptions/checkout")
def initiate_subscription_change(
    payload: CheckoutRequest,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    if payload.billing_cycle not in {"monthly", "annual"}:
        raise AppError("Invalid billing_cycle", status_code=400, code="invalid_billing_cycle")

    plan = db.execute(
        select(SubscriptionPlan).where(
            SubscriptionPlan.code == payload.plan_code.lower().strip(),
            SubscriptionPlan.is_active.is_(True),
        )
    ).scalar_one_or_none()
    if plan is None:
        raise AppError("Subscription plan not found", status_code=404, code="plan_not_found")

    amount_cents = plan.annual_price_cents if payload.billing_cycle == "annual" else plan.monthly_price_cents
    now = datetime.now(timezone.utc)

    # Free tier downgrade/activation does not require payment gateway
    if amount_cents == 0:
        for old_sub in db.execute(
            select(Subscription).where(Subscription.user_id == user.id, Subscription.status == "active")
        ).scalars():
            old_sub.status = "canceled"
        new_sub = Subscription(
            user_id=user.id,
            plan_id=plan.id,
            provider="internal",
            status="active",
            billing_cycle=payload.billing_cycle,
            current_period_start=now,
        )
        db.add(new_sub)
        db.commit()
        return {"activated": True, "plan_code": plan.code}

    settings = get_settings()
    if settings.payment_provider == "stripe":
        if not settings.stripe_secret_key.strip():
            raise AppError(
                "Paid subscriptions require STRIPE_SECRET_KEY to be configured.",
                status_code=503,
                code="payment_provider_unconfigured",
            )
        resp = httpx.post(
            "https://api.stripe.com/v1/checkout/sessions",
            auth=(settings.stripe_secret_key.strip(), ""),
            data={
                "mode": "payment",
                "success_url": f"{settings.frontend_url}/photographer?billing=success",
                "cancel_url": f"{settings.frontend_url}/photographer?billing=canceled",
                "customer_email": user.email,
                "line_items[0][price_data][currency]": plan.currency.lower(),
                "line_items[0][price_data][unit_amount]": str(amount_cents),
                "line_items[0][price_data][product_data][name]": f"MOMENTRA AI {plan.name} ({payload.billing_cycle})",
                "line_items[0][quantity]": "1",
            },
            timeout=15,
        )
        if resp.status_code >= 400:
            raise AppError("Failed to create Stripe checkout session", status_code=502, code="stripe_error")
        session_json = resp.json()
        payment = Payment(
            user_id=user.id,
            provider="stripe",
            provider_payment_id=session_json["id"],
            amount_cents=amount_cents,
            currency=plan.currency,
            status="pending",
            raw_metadata_json={"plan_id": plan.id, "billing_cycle": payload.billing_cycle},
        )
        db.add(payment)
        db.commit()
        return {
            "activated": False,
            "payment_id": payment.id,
            "provider": "stripe",
            "checkout_url": session_json.get("url"),
        }

    if settings.payment_provider == "razorpay":
        if not settings.razorpay_key_id.strip() or not settings.razorpay_key_secret.strip():
            raise AppError(
                "Paid subscriptions require RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET.",
                status_code=503,
                code="payment_provider_unconfigured",
            )
        resp = httpx.post(
            "https://api.razorpay.com/v1/orders",
            auth=(settings.razorpay_key_id.strip(), settings.razorpay_key_secret.strip()),
            json={
                "amount": amount_cents,
                "currency": plan.currency,
                "notes": {"user_id": user.id, "plan_code": plan.code},
            },
            timeout=15,
        )
        if resp.status_code >= 400:
            raise AppError("Failed to create Razorpay order", status_code=502, code="razorpay_error")
        order_json = resp.json()
        payment = Payment(
            user_id=user.id,
            provider="razorpay",
            provider_payment_id=order_json["id"],
            amount_cents=amount_cents,
            currency=plan.currency,
            status="pending",
            raw_metadata_json={"plan_id": plan.id, "billing_cycle": payload.billing_cycle},
        )
        db.add(payment)
        db.commit()
        return {
            "activated": False,
            "payment_id": payment.id,
            "provider": "razorpay",
            "order_id": order_json["id"],
            "key_id": settings.razorpay_key_id,
            "amount_cents": amount_cents,
            "currency": plan.currency,
        }

    raise AppError("Unsupported payment provider", status_code=500, code="invalid_payment_provider")


@router.post("/subscriptions/verify")
def verify_subscription_payment(
    payload: VerifyPaymentRequest,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    payment = db.execute(
        select(Payment).where(Payment.id == payload.payment_id, Payment.user_id == user.id)
    ).scalar_one_or_none()
    if payment is None:
        raise AppError("Payment record not found", status_code=404, code="payment_not_found")
    if payment.status == "verified":
        return {"verified": True, "message": "Payment already verified."}

    settings = get_settings()
    if payment.provider == "razorpay":
        if not payload.provider_order_id or not payload.signature or not settings.razorpay_key_secret:
            raise AppError("Missing Razorpay signature verification fields", status_code=400, code="verification_failed")
        expected_sig = hmac.new(
            settings.razorpay_key_secret.encode("utf-8"),
            f"{payload.provider_order_id}|{payload.provider_payment_id}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected_sig, payload.signature):
            payment.status = "failed"
            db.commit()
            raise AppError("Invalid payment signature", status_code=400, code="invalid_signature")
    elif payment.provider == "stripe":
        if not settings.stripe_secret_key:
            raise AppError("Stripe secret key not configured", status_code=503, code="payment_provider_unconfigured")
        resp = httpx.get(
            f"https://api.stripe.com/v1/checkout/sessions/{payment.provider_payment_id}",
            auth=(settings.stripe_secret_key.strip(), ""),
            timeout=15,
        )
        if resp.status_code >= 400 or resp.json().get("payment_status") != "paid":
            raise AppError("Stripe payment has not been completed", status_code=402, code="payment_unpaid")

    meta = payment.raw_metadata_json or {}
    plan_id = meta.get("plan_id")
    billing_cycle = meta.get("billing_cycle", "monthly")
    now = datetime.now(timezone.utc)
    period_days = 365 if billing_cycle == "annual" else 30

    for old_sub in db.execute(
        select(Subscription).where(Subscription.user_id == user.id, Subscription.status == "active")
    ).scalars():
        old_sub.status = "canceled"

    sub = Subscription(
        user_id=user.id,
        plan_id=plan_id,
        provider=payment.provider,
        provider_subscription_id=payload.provider_payment_id,
        status="active",
        billing_cycle=billing_cycle,
        current_period_start=now,
        current_period_end=now + timedelta(days=period_days),
    )
    db.add(sub)
    db.flush()

    payment.subscription_id = sub.id
    payment.status = "verified"
    payment.verified_at = now
    db.commit()
    return {"verified": True, "subscription_id": sub.id}
