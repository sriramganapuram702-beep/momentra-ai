"""Authentication and role-based authorization dependencies."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.models.users import User, UserSession
from app.services.security import hash_session_token


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass
class AuthContext:
    user: User
    session: UserSession


def get_auth_context(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthContext:
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            raw_token = auth_header[7:].strip()

    if not raw_token:
        raise AppError("Authentication required", status_code=401, code="unauthenticated")

    token_hash = hash_session_token(raw_token)
    session = db.execute(
        select(UserSession).where(UserSession.token_hash == token_hash)
    ).scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if (
        session is None
        or session.revoked_at is not None
        or _ensure_utc(session.expires_at) <= now
    ):
        raise AppError("Session expired or invalid", status_code=401, code="invalid_session")

    user = db.execute(
        select(User).where(User.id == session.user_id)
    ).scalar_one_or_none()

    if user is None or user.deleted_at is not None:
        raise AppError("Account not found", status_code=401, code="account_not_found")
    if user.status != "active":
        raise AppError("Account is suspended", status_code=403, code="account_suspended")

    # Sliding session renewal if past half of TTL
    last_seen = _ensure_utc(session.last_seen_at)
    if (now - last_seen) > timedelta(minutes=15):
        session.last_seen_at = now
        half_ttl = timedelta(hours=settings.session_ttl_hours / 2)
        if (_ensure_utc(session.expires_at) - now) < half_ttl:
            session.expires_at = now + timedelta(hours=settings.session_ttl_hours)
        db.commit()

    return AuthContext(user=user, session=session)


def get_current_user(ctx: AuthContext = Depends(get_auth_context)) -> User:
    return ctx.user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    def _role_guard(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise AppError(
                message="You do not have permission to access this resource",
                status_code=403,
                code="forbidden",
            )
        return user

    return _role_guard
