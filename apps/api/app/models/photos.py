"""Photo, Favorite, and Download models."""

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, new_uuid


class Photo(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "photos"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False
    )
    album_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("albums.id", ondelete="SET NULL"), index=True, nullable=True
    )
    uploaded_by_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )

    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    thumbnail_key: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    watermarked_key: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    file_hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    exif_json: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    # Upload & AI processing lifecycle
    upload_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending"
    )  # pending | uploaded | failed
    processing_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="queued", index=True
    )  # queued | processing | completed | failed | skipped
    processing_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    model_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    faces_detected_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quality_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ai_tags_json: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)

    __table_args__ = (
        Index("ix_photo_event_hash", "event_id", "file_hash_sha256"),
        Index("ix_photo_event_proc_status", "event_id", "processing_status"),
    )


class Favorite(Base, TimestampMixin):
    __tablename__ = "favorites"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False
    )
    photo_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("photos.id", ondelete="CASCADE"), index=True, nullable=False
    )

    __table_args__ = (UniqueConstraint("user_id", "photo_id", name="uq_user_photo_favorite"),)


class Download(Base, TimestampMixin):
    __tablename__ = "downloads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False
    )
    photo_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("photos.id", ondelete="SET NULL"), index=True, nullable=True
    )
    download_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default="single"
    )  # single | zip
    photo_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
