"""Centralized event authorization and permission verification helpers."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.events import Event, EventCollaborator, EventPermission
from app.models.users import User

EVENT_CATEGORIES = {
    "weddings",
    "engagements",
    "birthdays",
    "college_festivals",
    "college_graduations",
    "corporate_events",
    "conferences",
    "sports_events",
    "family_celebrations",
    "other",
}

ROLE_DEFAULT_PERMISSIONS = {
    "co_owner": {
        "upload_photos",
        "delete_photos",
        "edit_event",
        "manage_albums",
        "view_analytics",
        "manage_collaborators",
    },
    "editor": {"upload_photos", "delete_photos", "edit_event", "manage_albums", "view_analytics"},
    "uploader": {"upload_photos", "manage_albums"},
    "viewer": {"view_analytics"},
}


def get_event_or_404(db: Session, event_id: str) -> Event:
    event = db.execute(
        select(Event).where(Event.id == event_id, Event.deleted_at.is_(None))
    ).scalar_one_or_none()
    if event is None:
        raise AppError("Event not found", status_code=404, code="event_not_found")
    return event


def assert_event_permission(
    db: Session,
    event: Event,
    user: User,
    required_permission: Optional[str] = None,
) -> None:
    """Verify user is super_admin, event owner, or an active collaborator with the needed permission."""
    if user.role == "super_admin" or event.owner_id == user.id:
        return

    collab = db.execute(
        select(EventCollaborator).where(
            EventCollaborator.event_id == event.id,
            EventCollaborator.user_id == user.id,
            EventCollaborator.status == "active",
        )
    ).scalar_one_or_none()

    if collab is None:
        raise AppError("You do not have access to this event", status_code=403, code="event_forbidden")

    if required_permission is None:
        return

    explicit = db.execute(
        select(EventPermission).where(
            EventPermission.collaborator_id == collab.id,
            EventPermission.permission_key == required_permission,
        )
    ).scalar_one_or_none()

    if explicit is not None:
        allowed = explicit.granted
    else:
        allowed = required_permission in ROLE_DEFAULT_PERMISSIONS.get(collab.role_label, set())

    if not allowed:
        raise AppError(
            f"Missing event permission: {required_permission}",
            status_code=403,
            code="permission_denied",
        )


def is_event_expired(event: Event) -> bool:
    if event.expires_at is None:
        return False
    exp = event.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    return exp <= datetime.now(timezone.utc)
