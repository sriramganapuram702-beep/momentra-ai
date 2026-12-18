"""Event management, QR generation, event validation, albums, and collaborator routes."""

import io
import re
import secrets
from datetime import datetime, timezone
from typing import List, Optional

import qrcode
from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.models.events import Album, Event, EventCollaborator, EventPermission
from app.models.saas import ActivityLog, Subscription, SubscriptionPlan
from app.models.users import User
from app.services.event_access import (
    EVENT_CATEGORIES,
    ROLE_DEFAULT_PERMISSIONS,
    assert_event_permission,
    get_event_or_404,
    is_event_expired,
)
from app.services.security import hash_passcode, verify_passcode

router = APIRouter(prefix="/events", tags=["Events"])


def _generate_public_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    p1 = "".join(secrets.choice(alphabet) for _ in range(4))
    p2 = "".join(secrets.choice(alphabet) for _ in range(4))
    return f"MOM-{p1}-{p2}"


def _make_slug(title: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "event"
    return f"{clean[:70]}-{secrets.token_hex(3)}"


def _serialize_event(event: Event) -> dict:
    settings = get_settings()
    return {
        "id": event.id,
        "public_code": event.public_code,
        "slug": event.slug,
        "owner_id": event.owner_id,
        "title": event.title,
        "description": event.description,
        "category": event.category,
        "event_date": event.event_date.isoformat() if event.event_date else None,
        "location": event.location,
        "cover_photo_key": event.cover_photo_key,
        "access_mode": event.access_mode,
        "has_passcode": bool(event.access_passcode_hash),
        "expires_at": event.expires_at.isoformat() if event.expires_at else None,
        "is_expired": is_event_expired(event),
        "allow_downloads": event.allow_downloads,
        "allow_zip_downloads": event.allow_zip_downloads,
        "watermark_enabled": event.watermark_enabled,
        "watermark_text_override": event.watermark_text_override,
        "status": event.status,
        "event_url": f"{settings.frontend_url}/attendee/events/{event.public_code}",
        "qr_url": f"{settings.api_base_url}{settings.api_prefix}/events/{event.id}/qr",
        "stats": {
            "total_photos": event.total_photos,
            "processed_photos": event.processed_photos,
            "total_faces": event.total_faces,
            "total_searches": event.total_searches,
            "total_downloads": event.total_downloads,
        },
        "created_at": event.created_at.isoformat(),
        "updated_at": event.updated_at.isoformat(),
    }


class EventCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=220)
    description: Optional[str] = Field(default=None, max_length=4000)
    category: str = Field(default="other")
    event_date: Optional[datetime] = None
    location: Optional[str] = Field(default=None, max_length=255)
    access_mode: str = Field(default="public_code")
    access_passcode: Optional[str] = Field(default=None, min_length=4, max_length=64)
    expires_at: Optional[datetime] = None
    allow_downloads: bool = True
    allow_zip_downloads: bool = True
    watermark_enabled: bool = False
    watermark_text_override: Optional[str] = Field(default=None, max_length=120)


class EventUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=220)
    description: Optional[str] = Field(default=None, max_length=4000)
    category: Optional[str] = None
    event_date: Optional[datetime] = None
    location: Optional[str] = Field(default=None, max_length=255)
    access_mode: Optional[str] = None
    access_passcode: Optional[str] = Field(default=None, min_length=4, max_length=64)
    expires_at: Optional[datetime] = None
    allow_downloads: Optional[bool] = None
    allow_zip_downloads: Optional[bool] = None
    watermark_enabled: Optional[bool] = None
    watermark_text_override: Optional[str] = Field(default=None, max_length=120)
    status: Optional[str] = None


class ValidateEventRequest(BaseModel):
    event_code: str = Field(min_length=4, max_length=160)
    passcode: Optional[str] = None


class AlbumCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)


class CollaboratorInviteRequest(BaseModel):
    email: EmailStr
    role_label: str = Field(default="editor")
    permissions: Optional[List[str]] = None


@router.post("", status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventCreateRequest,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    if payload.category not in EVENT_CATEGORIES:
        raise AppError(
            f"Category must be one of: {', '.join(sorted(EVENT_CATEGORIES))}",
            status_code=400,
            code="invalid_category",
        )
    if payload.access_mode not in {"public_code", "passcode", "invite_only"}:
        raise AppError("Invalid access_mode", status_code=400, code="invalid_access_mode")
    if payload.access_mode == "passcode" and not payload.access_passcode:
        raise AppError("Passcode is required when access_mode is passcode", status_code=400, code="passcode_required")

    # Enforce subscription active-event limit for photographers
    if user.role == "photographer":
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
                active_count = db.execute(
                    select(func.count(Event.id)).where(
                        Event.owner_id == user.id,
                        Event.deleted_at.is_(None),
                        Event.status != "archived",
                    )
                ).scalar_one()
                if active_count >= plan.max_events:
                    raise AppError(
                        f"Your {plan.name} plan allows up to {plan.max_events} active events. Upgrade your plan or archive an existing event.",
                        status_code=403,
                        code="plan_event_limit_reached",
                    )

    public_code = _generate_public_code()
    while db.execute(select(Event.id).where(Event.public_code == public_code)).scalar_one_or_none():
        public_code = _generate_public_code()

    event = Event(
        public_code=public_code,
        slug=_make_slug(payload.title),
        owner_id=user.id,
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        category=payload.category,
        event_date=payload.event_date,
        location=payload.location.strip() if payload.location else None,
        access_mode=payload.access_mode,
        access_passcode_hash=hash_passcode(payload.access_passcode) if payload.access_passcode else None,
        expires_at=payload.expires_at,
        allow_downloads=payload.allow_downloads,
        allow_zip_downloads=payload.allow_zip_downloads,
        watermark_enabled=payload.watermark_enabled,
        watermark_text_override=payload.watermark_text_override,
        status="active",
    )
    db.add(event)
    db.flush()

    # Create a default Highlights album
    db.add(Album(event_id=event.id, name="All Event Photos", description="Primary event gallery", sort_order=0))
    db.add(
        ActivityLog(
            actor_user_id=user.id,
            event_id=event.id,
            action="event.created",
            resource_type="event",
            resource_id=event.id,
            metadata_json={"public_code": event.public_code, "title": event.title},
        )
    )
    db.commit()
    db.refresh(event)
    return _serialize_event(event)


@router.get("")
def list_my_events(
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    collab_event_ids = select(EventCollaborator.event_id).where(
        EventCollaborator.user_id == user.id,
        EventCollaborator.status == "active",
    )
    stmt = select(Event).where(Event.deleted_at.is_(None))
    if user.role != "super_admin":
        stmt = stmt.where(or_(Event.owner_id == user.id, Event.id.in_(collab_event_ids)))
    stmt = stmt.order_by(desc(Event.created_at))
    events = db.execute(stmt).scalars().all()
    return {"events": [_serialize_event(e) for e in events]}


@router.post("/validate")
def validate_event_code(
    payload: ValidateEventRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_code = payload.event_code.strip()
    m = re.search(r"MOM-[A-Z0-9]{4}-[A-Z0-9]{4}", raw_code, re.IGNORECASE)
    code = m.group(0).upper() if m else raw_code
    event = db.execute(
        select(Event).where(
            Event.deleted_at.is_(None),
            or_(Event.public_code == code.upper(), Event.slug == code, Event.id == code),
        )
    ).scalar_one_or_none()

    if event is None or event.status == "archived":
        raise AppError("Event not found or no longer active.", status_code=404, code="event_not_found")
    if is_event_expired(event):
        raise AppError("This event gallery has expired.", status_code=410, code="event_expired")

    passcode_valid = True
    if event.access_mode == "passcode":
        if not payload.passcode:
            passcode_valid = False
        elif not event.access_passcode_hash or not verify_passcode(payload.passcode, event.access_passcode_hash):
            raise AppError("Incorrect event passcode.", status_code=403, code="invalid_passcode")

    return {
        "valid": True,
        "requires_passcode": event.access_mode == "passcode" and not passcode_valid,
        "event": {
            "id": event.id,
            "public_code": event.public_code,
            "title": event.title,
            "description": event.description,
            "category": event.category,
            "event_date": event.event_date.isoformat() if event.event_date else None,
            "location": event.location,
            "access_mode": event.access_mode,
            "allow_downloads": event.allow_downloads,
            "allow_zip_downloads": event.allow_zip_downloads,
            "total_photos": event.total_photos,
            "processed_photos": event.processed_photos,
        },
    }


@router.get("/{event_id}")
def get_event_details(
    event_id: str,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    assert_event_permission(db, event, user)
    return _serialize_event(event)


@router.patch("/{event_id}")
def update_event(
    event_id: str,
    payload: EventUpdateRequest,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    assert_event_permission(db, event, user, "edit_event")

    if payload.category is not None:
        if payload.category not in EVENT_CATEGORIES:
            raise AppError("Invalid event category", status_code=400, code="invalid_category")
        event.category = payload.category
    if payload.status is not None:
        if payload.status not in {"draft", "active", "archived"}:
            raise AppError("Invalid event status", status_code=400, code="invalid_status")
        event.status = payload.status
    if payload.access_mode is not None:
        if payload.access_mode not in {"public_code", "passcode", "invite_only"}:
            raise AppError("Invalid access_mode", status_code=400, code="invalid_access_mode")
        event.access_mode = payload.access_mode
    if payload.access_passcode is not None:
        event.access_passcode_hash = hash_passcode(payload.access_passcode)

    for field in (
        "title",
        "description",
        "event_date",
        "location",
        "expires_at",
        "allow_downloads",
        "allow_zip_downloads",
        "watermark_enabled",
        "watermark_text_override",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(event, field, val.strip() if isinstance(val, str) else val)

    db.add(
        ActivityLog(
            actor_user_id=user.id,
            event_id=event.id,
            action="event.updated",
            resource_type="event",
            resource_id=event.id,
        )
    )
    db.commit()
    db.refresh(event)
    return _serialize_event(event)


@router.delete("/{event_id}")
def delete_event(
    event_id: str,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    if user.role != "super_admin" and event.owner_id != user.id:
        raise AppError("Only the event owner can delete this event", status_code=403, code="forbidden")

    event.deleted_at = datetime.now(timezone.utc)
    event.status = "archived"
    db.add(
        ActivityLog(
            actor_user_id=user.id,
            event_id=event.id,
            action="event.deleted",
            resource_type="event",
            resource_id=event.id,
        )
    )
    db.commit()
    return {"message": "Event deleted successfully."}


@router.get("/{event_id}/qr")
def get_event_qr(
    event_id: str,
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    settings = get_settings()
    target_url = f"{settings.frontend_url}/attendee/events/{event.public_code}"

    qr = qrcode.QRCode(version=1, box_size=10, border=3)
    qr.add_data(target_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@router.get("/{event_id}/albums")
def list_albums(
    event_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    if user.role in {"photographer", "super_admin"}:
        assert_event_permission(db, event, user)
    albums = db.execute(
        select(Album)
        .where(Album.event_id == event.id, Album.deleted_at.is_(None))
        .order_by(Album.sort_order.asc(), Album.created_at.asc())
    ).scalars().all()
    return {
        "albums": [
            {
                "id": a.id,
                "name": a.name,
                "description": a.description,
                "is_smart_album": a.is_smart_album,
                "created_at": a.created_at.isoformat(),
            }
            for a in albums
        ]
    }


@router.post("/{event_id}/albums", status_code=status.HTTP_201_CREATED)
def create_album(
    event_id: str,
    payload: AlbumCreateRequest,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    assert_event_permission(db, event, user, "manage_albums")
    album = Album(
        event_id=event.id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
    )
    db.add(album)
    db.commit()
    db.refresh(album)
    return {
        "id": album.id,
        "name": album.name,
        "description": album.description,
        "created_at": album.created_at.isoformat(),
    }


@router.get("/{event_id}/collaborators")
def list_collaborators(
    event_id: str,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    assert_event_permission(db, event, user)
    collabs = db.execute(
        select(EventCollaborator).where(EventCollaborator.event_id == event.id)
    ).scalars().all()
    results = []
    for c in collabs:
        c_user = db.execute(select(User).where(User.id == c.user_id)).scalar_one_or_none()
        perms = db.execute(
            select(EventPermission).where(EventPermission.collaborator_id == c.id)
        ).scalars().all()
        results.append(
            {
                "id": c.id,
                "user_id": c.user_id,
                "email": c_user.email if c_user else None,
                "full_name": c_user.full_name if c_user else None,
                "role_label": c.role_label,
                "status": c.status,
                "permissions": [p.permission_key for p in perms if p.granted],
            }
        )
    return {"collaborators": results}


@router.post("/{event_id}/collaborators", status_code=status.HTTP_201_CREATED)
def add_collaborator(
    event_id: str,
    payload: CollaboratorInviteRequest,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    assert_event_permission(db, event, user, "manage_collaborators")

    if payload.role_label not in ROLE_DEFAULT_PERMISSIONS:
        raise AppError("Invalid collaborator role_label", status_code=400, code="invalid_role_label")

    target_email = payload.email.lower().strip()
    target_user = db.execute(
        select(User).where(User.email == target_email, User.deleted_at.is_(None))
    ).scalar_one_or_none()
    if target_user is None:
        target_user = User(
            email=target_email,
            role="photographer",
            status="active",
            is_email_verified=False,
        )
        db.add(target_user)
        db.flush()

    if target_user.id == event.owner_id:
        raise AppError("Event owner already has full access", status_code=400, code="already_owner")

    existing = db.execute(
        select(EventCollaborator).where(
            EventCollaborator.event_id == event.id,
            EventCollaborator.user_id == target_user.id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.role_label = payload.role_label
        existing.status = "active"
        collab = existing
    else:
        collab = EventCollaborator(
            event_id=event.id,
            user_id=target_user.id,
            invited_by_id=user.id,
            role_label=payload.role_label,
            status="active",
        )
        db.add(collab)
        db.flush()

    desired_perms = set(payload.permissions or ROLE_DEFAULT_PERMISSIONS[payload.role_label])
    existing_perms = db.execute(
        select(EventPermission).where(EventPermission.collaborator_id == collab.id)
    ).scalars().all()
    for p in existing_perms:
        db.delete(p)
    for perm_key in desired_perms:
        db.add(EventPermission(collaborator_id=collab.id, permission_key=perm_key, granted=True))

    db.commit()
    return {
        "id": collab.id,
        "email": target_user.email,
        "role_label": collab.role_label,
        "permissions": sorted(desired_perms),
    }


@router.delete("/{event_id}/collaborators/{collaborator_id}")
def remove_collaborator(
    event_id: str,
    collaborator_id: str,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    assert_event_permission(db, event, user, "manage_collaborators")
    collab = db.execute(
        select(EventCollaborator).where(
            EventCollaborator.id == collaborator_id,
            EventCollaborator.event_id == event.id,
        )
    ).scalar_one_or_none()
    if collab is None:
        raise AppError("Collaborator not found", status_code=404, code="not_found")
    collab.status = "revoked"
    db.commit()
    return {"message": "Collaborator removed."}
