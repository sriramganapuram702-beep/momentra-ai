"""Event, EventCollaborator, EventPermission, Album, and EventMembership models."""

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, new_uuid


class Event(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    public_code: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(160), unique=True, index=True, nullable=False)
    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="other", index=True)
    event_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    cover_photo_key: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Access & delivery settings
    access_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="event_code"
    )  # public_code | passcode | invite_only
    access_passcode_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    allow_downloads: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allow_zip_downloads: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    watermark_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    watermark_text_override: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="active", index=True
    )  # draft | active | archived

    # Denormalized counters kept transactionally in sync
    total_photos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    processed_photos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_faces: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_searches: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_downloads: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    albums: Mapped[list["Album"]] = relationship(back_populates="event", cascade="all, delete-orphan")
    collaborators: Mapped[list["EventCollaborator"]] = relationship(
        back_populates="event", cascade="all, delete-orphan"
    )


class EventCollaborator(Base, TimestampMixin):
    __tablename__ = "event_collaborators"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    invited_by_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    role_label: Mapped[str] = mapped_column(
        String(32), nullable=False, default="editor"
    )  # co_owner | editor | uploader | viewer
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="active"
    )  # pending | active | revoked

    event: Mapped["Event"] = relationship(back_populates="collaborators")
    permissions: Mapped[list["EventPermission"]] = relationship(
        back_populates="collaborator", cascade="all, delete-orphan"
    )

    __table_args__ = (UniqueConstraint("event_id", "user_id", name="uq_event_collaborator"),)


class EventPermission(Base, TimestampMixin):
    __tablename__ = "event_permissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    collaborator_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("event_collaborators.id", ondelete="CASCADE"), index=True, nullable=False
    )
    permission_key: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # upload_photos | delete_photos | edit_event | manage_albums | view_analytics | manage_collaborators
    granted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    collaborator: Mapped["EventCollaborator"] = relationship(back_populates="permissions")

    __table_args__ = (
        UniqueConstraint("collaborator_id", "permission_key", name="uq_collab_permission"),
    )


class Album(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "albums"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_smart_album: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    event: Mapped["Event"] = relationship(back_populates="albums")


class EventMembership(Base, TimestampMixin):
    __tablename__ = "event_memberships"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    joined_via: Mapped[str] = mapped_column(
        String(32), nullable=False, default="event_code"
    )  # qr | event_code | link | invite
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    last_accessed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (UniqueConstraint("event_id", "user_id", name="uq_event_membership"),)
