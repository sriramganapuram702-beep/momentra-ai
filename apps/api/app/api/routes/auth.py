"""Passwordless Email OTP authentication, session management, and account deletion routes."""

import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.models.biometrics import ConsentRecord, DataDeletionRequest
from app.models.saas import ActivityLog, Subscription, SubscriptionPlan
from app.models.users import OTPVerification, PhotographerProfile, User, UserSession
from app.services.email import email_service
from app.services.rate_limit import rate_limiter
from app.services.security import (
    generate_numeric_otp,
    generate_session_token,
    hash_otp,
    hash_session_token,
    verify_otp_hash,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

ALLOWED_PURPOSES = {"attendee_auth", "photographer_auth", "admin_auth"}


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _slugify(value: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "studio"
    return f"{base[:80]}-{secrets.token_hex(3)}"


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


class RequestOtpPayload(BaseModel):
    email: EmailStr
    purpose: str = Field(default="attendee_auth")


class VerifyOtpPayload(BaseModel):
    email: EmailStr
    purpose: str = Field(default="attendee_auth")
    otp: str = Field(pattern=r"^\d{6}$")
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    studio_name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    is_adult_declared: Optional[bool] = None


def _issue_otp(email: str, purpose: str, request: Request, db: Session) -> dict:
    if purpose not in ALLOWED_PURPOSES:
        raise AppError("Invalid authentication purpose", status_code=400, code="invalid_purpose")

    settings = get_settings()
    norm_email = email.lower().strip()
    ip = _client_ip(request)

    rate_limiter.check_or_raise(f"otp:ip:{ip}", limit=20, window_seconds=900)
    rate_limiter.check_or_raise(f"otp:email:{norm_email}", limit=6, window_seconds=900)

    if purpose == "admin_auth":
        existing_admin = db.execute(
            select(User).where(User.email == norm_email, User.role == "super_admin", User.deleted_at.is_(None))
        ).scalar_one_or_none()
        if existing_admin is None:
            raise AppError(
                "Super admin account not found for this email.",
                status_code=403,
                code="admin_not_found",
            )

    now = datetime.now(timezone.utc)
    latest_otp = db.execute(
        select(OTPVerification)
        .where(
            OTPVerification.email == norm_email,
            OTPVerification.purpose == purpose,
            OTPVerification.consumed_at.is_(None),
        )
        .order_by(desc(OTPVerification.created_at))
        .limit(1)
    ).scalar_one_or_none()

    if latest_otp is not None:
        resend_at = _ensure_utc(latest_otp.resend_available_at)
        if resend_at > now:
            retry_after = int((resend_at - now).total_seconds()) + 1
            raise AppError(
                message=f"Please wait {retry_after}s before requesting a new code.",
                status_code=429,
                code="otp_cooldown_active",
                details={"retry_after_seconds": retry_after},
            )

    otp = generate_numeric_otp(6)
    otp_record = OTPVerification(
        email=norm_email,
        purpose=purpose,
        requested_role=(
            "super_admin"
            if purpose == "admin_auth"
            else "photographer"
            if purpose == "photographer_auth"
            else "attendee"
        ),
        otp_hash=hash_otp(norm_email, purpose, otp),
        attempts=0,
        max_attempts=settings.otp_max_attempts,
        expires_at=now + timedelta(seconds=settings.otp_expiry_seconds),
        resend_available_at=now + timedelta(seconds=settings.otp_resend_cooldown_seconds),
        ip_address=ip,
    )
    db.add(otp_record)
    db.flush()

    channel = email_service.send_otp_email(norm_email, otp, purpose)
    db.commit()

    return {
        "message": "Verification code sent to your email.",
        "expires_in_seconds": settings.otp_expiry_seconds,
        "resend_cooldown_seconds": settings.otp_resend_cooldown_seconds,
        "delivery_channel": channel,
    }


@router.post("/request-otp")
def request_otp(payload: RequestOtpPayload, request: Request, db: Session = Depends(get_db)):
    return _issue_otp(payload.email, payload.purpose, request, db)


@router.post("/resend-otp")
def resend_otp(payload: RequestOtpPayload, request: Request, db: Session = Depends(get_db)):
    return _issue_otp(payload.email, payload.purpose, request, db)


@router.post("/verify-otp")
def verify_otp(
    payload: VerifyOtpPayload,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    if payload.purpose not in ALLOWED_PURPOSES:
        raise AppError("Invalid authentication purpose", status_code=400, code="invalid_purpose")

    settings = get_settings()
    norm_email = payload.email.lower().strip()
    ip = _client_ip(request)
    rate_limiter.check_or_raise(f"otp_verify:ip:{ip}", limit=30, window_seconds=900)

    now = datetime.now(timezone.utc)
    record = db.execute(
        select(OTPVerification)
        .where(
            OTPVerification.email == norm_email,
            OTPVerification.purpose == payload.purpose,
            OTPVerification.consumed_at.is_(None),
        )
        .order_by(desc(OTPVerification.created_at))
        .limit(1)
    ).scalar_one_or_none()

    if record is None:
        raise AppError(
            "No active verification code found. Please request a new code.",
            status_code=400,
            code="otp_not_found",
        )

    if _ensure_utc(record.expires_at) <= now:
        raise AppError(
            "Verification code has expired. Please request a new code.",
            status_code=400,
            code="otp_expired",
        )

    if record.attempts >= record.max_attempts:
        raise AppError(
            "Maximum verification attempts exceeded. Please request a new code.",
            status_code=429,
            code="otp_max_attempts",
        )

    if not verify_otp_hash(norm_email, payload.purpose, payload.otp, record.otp_hash):
        record.attempts += 1
        db.commit()
        remaining = max(0, record.max_attempts - record.attempts)
        raise AppError(
            message="Invalid verification code.",
            status_code=401,
            code="invalid_otp",
            details={"attempts_remaining": remaining},
        )

    # Consume OTP (single-use)
    record.consumed_at = now

    user = db.execute(
        select(User).where(User.email == norm_email)
    ).scalar_one_or_none()

    expected_role = record.requested_role
    if user is not None:
        if user.deleted_at is not None:
            raise AppError(
                "This account was scheduled for deletion and cannot be accessed.",
                status_code=403,
                code="account_deleted",
            )
        if user.status != "active":
            raise AppError("This account is currently suspended.", status_code=403, code="account_suspended")
        if user.role != expected_role:
            raise AppError(
                f"This email is registered as a {user.role}. Please sign in via the {user.role} portal.",
                status_code=403,
                code="role_mismatch",
            )
        user.is_email_verified = True
        user.last_login_at = now
        if payload.full_name and not user.full_name:
            user.full_name = payload.full_name.strip()
        if payload.is_adult_declared is not None and user.is_adult_declared is None:
            user.is_adult_declared = payload.is_adult_declared
    else:
        if expected_role == "super_admin":
            raise AppError("Super admin signup is disabled.", status_code=403, code="forbidden")

        user = User(
            email=norm_email,
            full_name=payload.full_name.strip() if payload.full_name else None,
            role=expected_role,
            status="active",
            is_email_verified=True,
            is_adult_declared=payload.is_adult_declared,
            last_login_at=now,
        )
        db.add(user)
        db.flush()

        if expected_role == "photographer":
            studio = (payload.studio_name or payload.full_name or norm_email.split("@")[0]).strip()
            db.add(
                PhotographerProfile(
                    user_id=user.id,
                    studio_name=studio,
                    slug=_slugify(studio),
                )
            )
            free_plan = db.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.code == "free")
            ).scalar_one_or_none()
            if free_plan is not None:
                db.add(
                    Subscription(
                        user_id=user.id,
                        plan_id=free_plan.id,
                        provider="internal",
                        status="active",
                        billing_cycle="monthly",
                        current_period_start=now,
                    )
                )

    raw_session_token = generate_session_token()
    session_record = UserSession(
        user_id=user.id,
        token_hash=hash_session_token(raw_session_token),
        role_snapshot=user.role,
        ip_address=ip,
        user_agent=request.headers.get("User-Agent", "")[:500],
        expires_at=now + timedelta(hours=settings.session_ttl_hours),
        last_seen_at=now,
    )
    db.add(session_record)
    db.add(
        ActivityLog(
            actor_user_id=user.id,
            action="auth.login",
            resource_type="user",
            resource_id=user.id,
            ip_address=ip,
            metadata_json={"purpose": payload.purpose, "role": user.role},
        )
    )
    db.commit()

    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )

    return _serialize_user_state(user, db)


def _serialize_user_state(user: User, db: Session) -> dict:
    profile_data = None
    subscription_data = None
    if user.role == "photographer":
        profile = db.execute(
            select(PhotographerProfile).where(PhotographerProfile.user_id == user.id)
        ).scalar_one_or_none()
        if profile is not None:
            profile_data = {
                "id": profile.id,
                "studio_name": profile.studio_name,
                "slug": profile.slug,
                "bio": profile.bio,
                "website_url": profile.website_url,
                "brand_primary_color": profile.brand_primary_color,
                "watermark_text": profile.watermark_text,
                "watermark_opacity": profile.watermark_opacity,
                "watermark_position": profile.watermark_position,
                "storage_used_bytes": profile.storage_used_bytes,
            }
        sub = db.execute(
            select(Subscription)
            .where(Subscription.user_id == user.id, Subscription.status == "active")
            .order_by(desc(Subscription.created_at))
            .limit(1)
        ).scalar_one_or_none()
        if sub is not None:
            plan = db.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id)
            ).scalar_one_or_none()
            if plan is not None:
                subscription_data = {
                    "id": sub.id,
                    "status": sub.status,
                    "billing_cycle": sub.billing_cycle,
                    "plan": {
                        "code": plan.code,
                        "name": plan.name,
                        "max_events": plan.max_events,
                        "max_storage_bytes": plan.max_storage_bytes,
                        "max_photos_per_event": plan.max_photos_per_event,
                        "max_collaborators": plan.max_collaborators,
                        "custom_branding_enabled": plan.custom_branding_enabled,
                        "priority_processing_enabled": plan.priority_processing_enabled,
                    },
                }

    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "status": user.status,
            "is_email_verified": user.is_email_verified,
            "is_adult_declared": user.is_adult_declared,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            "created_at": user.created_at.isoformat(),
        },
        "photographer_profile": profile_data,
        "subscription": subscription_data,
    }


class ProfileUpdatePayload(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    is_adult_declared: Optional[bool] = None
    studio_name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    bio: Optional[str] = Field(default=None, max_length=2000)
    website_url: Optional[str] = Field(default=None, max_length=500)


@router.get("/me")
def get_me(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    return _serialize_user_state(ctx.user, db)


@router.patch("/profile")
def update_my_profile(
    payload: ProfileUpdatePayload,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    user = ctx.user
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.is_adult_declared is not None:
        user.is_adult_declared = payload.is_adult_declared

    if user.role == "photographer":
        profile = db.execute(
            select(PhotographerProfile).where(PhotographerProfile.user_id == user.id)
        ).scalar_one_or_none()
        if profile is not None:
            if payload.studio_name is not None:
                profile.studio_name = payload.studio_name.strip()
            if payload.bio is not None:
                profile.bio = payload.bio.strip()
            if payload.website_url is not None:
                profile.website_url = payload.website_url.strip()

    db.add(
        ActivityLog(
            actor_user_id=user.id,
            action="auth.profile_updated",
            resource_type="user",
            resource_id=user.id,
        )
    )
    db.commit()
    db.refresh(user)
    return _serialize_user_state(user, db)


@router.post("/logout")
def logout(
    response: Response,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    ctx.session.revoked_at = now
    db.add(
        ActivityLog(
            actor_user_id=ctx.user.id,
            action="auth.logout",
            resource_type="user_session",
            resource_id=ctx.session.id,
        )
    )
    db.commit()

    settings = get_settings()
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return {"message": "Signed out successfully."}


@router.delete("/account", status_code=status.HTTP_200_OK)
def delete_my_account(
    response: Response,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    user = ctx.user
    user.deleted_at = now
    user.status = "pending_deletion"

    # Revoke all active sessions
    active_sessions = db.execute(
        select(UserSession).where(
            UserSession.user_id == user.id, UserSession.revoked_at.is_(None)
        )
    ).scalars().all()
    for sess in active_sessions:
        sess.revoked_at = now

    # Withdraw all active biometric consents
    consents = db.execute(
        select(ConsentRecord).where(
            ConsentRecord.user_id == user.id, ConsentRecord.withdrawn_at.is_(None)
        )
    ).scalars().all()
    for consent in consents:
        consent.withdrawn_at = now
        consent.consent_granted = False

    db.add(
        DataDeletionRequest(
            user_id=user.id,
            scope="full_account",
            reason="Self-service account deletion request",
            status="completed",
            processed_at=now,
        )
    )
    db.add(
        ActivityLog(
            actor_user_id=user.id,
            action="auth.account_deleted",
            resource_type="user",
            resource_id=user.id,
        )
    )
    db.commit()

    settings = get_settings()
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return {"message": "Account scheduled for deletion and all sessions revoked."}
