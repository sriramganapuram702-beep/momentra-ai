"""Super Admin platform overview, user/photographer moderation, plan configuration, and audit logs."""

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.database import get_db
from app.core.errors import AppError
from app.models.biometrics import FaceRecord, SearchResult, SearchSession
from app.models.events import Event
from app.models.photos import Photo
from app.models.saas import ActivityLog, SubscriptionPlan, SupportRequest
from app.models.users import PhotographerProfile, User, UserSession

router = APIRouter(prefix="/admin", tags=["Super Admin"])


class SupportUpdateRequest(BaseModel):
    status: str
    admin_notes: Optional[str] = Field(default=None, max_length=2000)


class PlanLimitsUpdateRequest(BaseModel):
    max_events: Optional[int] = Field(default=None, ge=1)
    max_storage_bytes: Optional[int] = Field(default=None, ge=1024)
    max_photos_per_event: Optional[int] = Field(default=None, ge=1)
    max_collaborators: Optional[int] = Field(default=None, ge=0)


@router.get("/overview")
def platform_overview(
    _admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    return {
        "users": {
            "total": db.execute(select(func.count(User.id)).where(User.deleted_at.is_(None))).scalar_one(),
            "photographers": db.execute(
                select(func.count(User.id)).where(User.role == "photographer", User.deleted_at.is_(None))
            ).scalar_one(),
            "attendees": db.execute(
                select(func.count(User.id)).where(User.role == "attendee", User.deleted_at.is_(None))
            ).scalar_one(),
        },
        "events": {
            "total": db.execute(select(func.count(Event.id)).where(Event.deleted_at.is_(None))).scalar_one(),
            "active": db.execute(
                select(func.count(Event.id)).where(Event.status == "active", Event.deleted_at.is_(None))
            ).scalar_one(),
        },
        "media": {
            "total_photos": db.execute(
                select(func.count(Photo.id)).where(Photo.deleted_at.is_(None), Photo.upload_status == "uploaded")
            ).scalar_one(),
            "processed_photos": db.execute(
                select(func.count(Photo.id)).where(
                    Photo.deleted_at.is_(None), Photo.processing_status == "completed"
                )
            ).scalar_one(),
            "failed_photos": db.execute(
                select(func.count(Photo.id)).where(
                    Photo.deleted_at.is_(None), Photo.processing_status == "failed"
                )
            ).scalar_one(),
            "total_faces": db.execute(select(func.count(FaceRecord.id))).scalar_one(),
            "total_storage_bytes": db.execute(
                select(func.coalesce(func.sum(PhotographerProfile.storage_used_bytes), 0))
            ).scalar_one(),
        },
        "ai_searches": {
            "total_sessions": db.execute(select(func.count(SearchSession.id))).scalar_one(),
            "reported_false_matches": db.execute(
                select(func.count(SearchResult.id)).where(SearchResult.is_reported_false_match.is_(True))
            ).scalar_one(),
        },
        "support_open": db.execute(
            select(func.count(SupportRequest.id)).where(SupportRequest.status == "open")
        ).scalar_one(),
    }


@router.get("/photographers")
def list_photographers(
    _admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(User, PhotographerProfile)
        .outerjoin(PhotographerProfile, PhotographerProfile.user_id == User.id)
        .where(User.role == "photographer", User.deleted_at.is_(None))
        .order_by(desc(User.created_at))
    ).all()
    return {
        "photographers": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "status": u.status,
                "studio_name": p.studio_name if p else None,
                "storage_used_bytes": p.storage_used_bytes if p else 0,
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
                "created_at": u.created_at.isoformat(),
            }
            for u, p in rows
        ]
    }


@router.post("/users/{user_id}/suspend")
def suspend_user(
    user_id: str,
    admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    target = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if target is None:
        raise AppError("User not found", status_code=404, code="user_not_found")
    if target.id == admin.id:
        raise AppError("Cannot suspend yourself", status_code=400, code="cannot_suspend_self")
    target.status = "suspended"
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    for sess in db.execute(
        select(UserSession).where(UserSession.user_id == target.id, UserSession.revoked_at.is_(None))
    ).scalars():
        sess.revoked_at = now
    db.add(
        ActivityLog(
            actor_user_id=admin.id,
            action="admin.user_suspended",
            resource_type="user",
            resource_id=target.id,
        )
    )
    db.commit()
    return {"status": "suspended"}


@router.post("/users/{user_id}/restore")
def restore_user(
    user_id: str,
    admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    target = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if target is None:
        raise AppError("User not found", status_code=404, code="user_not_found")
    target.status = "active"
    db.add(
        ActivityLog(
            actor_user_id=admin.id,
            action="admin.user_restored",
            resource_type="user",
            resource_id=target.id,
        )
    )
    db.commit()
    return {"status": "active"}


@router.patch("/plans/{plan_code}")
def update_plan_limits(
    plan_code: str,
    payload: PlanLimitsUpdateRequest,
    _admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    plan = db.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == plan_code)).scalar_one_or_none()
    if plan is None:
        raise AppError("Plan not found", status_code=404, code="plan_not_found")
    for field in ("max_events", "max_storage_bytes", "max_photos_per_event", "max_collaborators"):
        val = getattr(payload, field)
        if val is not None:
            setattr(plan, field, val)
    db.commit()
    db.refresh(plan)
    return {"code": plan.code, "max_events": plan.max_events, "max_storage_bytes": plan.max_storage_bytes}


@router.get("/audit-logs")
def list_audit_logs(
    _admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    logs = db.execute(select(ActivityLog).order_by(desc(ActivityLog.created_at)).limit(100)).scalars().all()
    return {
        "logs": [
            {
                "id": l.id,
                "actor_user_id": l.actor_user_id,
                "event_id": l.event_id,
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "ip_address": l.ip_address,
                "metadata": l.metadata_json,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ]
    }


@router.get("/support")
def list_support_requests(
    _admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    items = db.execute(select(SupportRequest).order_by(desc(SupportRequest.created_at)).limit(100)).scalars().all()
    return {
        "requests": [
            {
                "id": r.id,
                "email": r.email,
                "subject": r.subject,
                "category": r.category,
                "message": r.message,
                "status": r.status,
                "admin_notes": r.admin_notes,
                "created_at": r.created_at.isoformat(),
            }
            for r in items
        ]
    }


@router.patch("/support/{request_id}")
def update_support_request(
    request_id: str,
    payload: SupportUpdateRequest,
    _admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    if payload.status not in {"open", "in_review", "resolved", "closed"}:
        raise AppError("Invalid support status", status_code=400, code="invalid_status")
    req = db.execute(select(SupportRequest).where(SupportRequest.id == request_id)).scalar_one_or_none()
    if req is None:
        raise AppError("Support request not found", status_code=404, code="not_found")
    req.status = payload.status
    if payload.admin_notes is not None:
        req.admin_notes = payload.admin_notes
    db.commit()
    return {"id": req.id, "status": req.status}
