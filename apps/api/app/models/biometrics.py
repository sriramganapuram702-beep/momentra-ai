"""FaceRecord, FaceEmbedding, ConsentRecord, SearchSession, SearchResult, and DataDeletionRequest models."""

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import EmbeddingVector, TimestampMixin, new_uuid


class FaceRecord(Base, TimestampMixin):
    __tablename__ = "face_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False
    )
    photo_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("photos.id", ondelete="CASCADE"), index=True, nullable=False
    )
    bbox_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)  # {x, y, w, h}
    detection_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    quality_score: Mapped[float] = mapped_column(Float, nullable=False)
    is_eligible_for_matching: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)

    embedding: Mapped[Optional["FaceEmbedding"]] = relationship(
        back_populates="face_record", uselist=False, cascade="all, delete-orphan"
    )


class FaceEmbedding(Base, TimestampMixin):
    __tablename__ = "face_embeddings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False
    )
    face_record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("face_records.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    photo_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("photos.id", ondelete="CASCADE"), index=True, nullable=False
    )
    embedding: Mapped[list[float]] = mapped_column(EmbeddingVector(512), nullable=False)
    embedding_norm: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)

    face_record: Mapped["FaceRecord"] = relationship(back_populates="embedding")

    __table_args__ = (Index("ix_embedding_event_photo", "event_id", "photo_id"),)


class ConsentRecord(Base, TimestampMixin):
    __tablename__ = "consent_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False
    )
    consent_type: Mapped[str] = mapped_column(
        String(64), nullable=False, default="biometric_event_matching"
    )
    consent_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    is_adult_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    consent_granted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    consented_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    withdrawn_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)


class SearchSession(Base, TimestampMixin):
    __tablename__ = "search_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False
    )
    consent_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("consent_records.id", ondelete="SET NULL"), nullable=True
    )
    search_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="biometric_selfie"
    )  # biometric_selfie | non_biometric_browse
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="queued", index=True
    )  # queued | processing | completed | failed
    progress_pct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_candidates: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    matches_found: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    threshold_used: Mapped[float] = mapped_column(Float, default=0.42, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    temp_selfie_key: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    temp_selfie_purged_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    results: Mapped[list["SearchResult"]] = relationship(
        back_populates="search_session", cascade="all, delete-orphan"
    )


class SearchResult(Base, TimestampMixin):
    __tablename__ = "search_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    search_session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("search_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False
    )
    photo_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("photos.id", ondelete="CASCADE"), index=True, nullable=False
    )
    face_record_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("face_records.id", ondelete="SET NULL"), nullable=True
    )
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_label: Mapped[str] = mapped_column(String(32), nullable=False)  # high | medium | review
    is_reported_false_match: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    false_match_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_by_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    search_session: Mapped["SearchSession"] = relationship(back_populates="results")


class DataDeletionRequest(Base, TimestampMixin):
    __tablename__ = "data_deletion_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    scope: Mapped[str] = mapped_column(
        String(32), nullable=False, default="biometrics_and_account"
    )  # event_biometrics | all_biometrics | full_account
    event_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("events.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending"
    )  # pending | processing | completed
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
