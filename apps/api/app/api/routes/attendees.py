"""Attendee event discovery, consent management, selfie AI matching, gallery, favorites, and downloads."""

import io
import re
import tempfile
import zipfile
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.models.biometrics import (
    ConsentRecord,
    DataDeletionRequest,
    SearchResult,
    SearchSession,
)
from app.models.events import Event, EventMembership
from app.models.photos import Download, Favorite, Photo
from app.models.saas import ActivityLog
from app.models.users import PhotographerProfile, User
from app.services.event_access import get_event_or_404, is_event_expired
from app.services.pipeline import run_attendee_search_sync
from app.services.rate_limit import rate_limiter
from app.services.security import verify_passcode
from app.services.storage import (
    ALLOWED_MIME_TYPES,
    MAX_FILE_SIZE_BYTES,
    apply_watermark_bytes,
    storage_service,
    validate_and_inspect_image,
)

router = APIRouter(prefix="/attendees", tags=["Attendees"])


class JoinEventRequest(BaseModel):
    event_code: str = Field(min_length=4, max_length=160)
    passcode: Optional[str] = None
    joined_via: str = Field(default="event_code")


class ConsentRequest(BaseModel):
    is_adult_confirmed: bool
    consent_granted: bool = True
    consent_version: str = Field(default="1.0", max_length=32)


class FalseMatchReportRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=1000)


class ZipDownloadRequest(BaseModel):
    photo_ids: List[str] = Field(min_length=1, max_length=100)


class DataDeletionPayload(BaseModel):
    scope: str = Field(default="all_biometrics")  # event_biometrics | all_biometrics
    event_id: Optional[str] = None
    reason: Optional[str] = Field(default=None, max_length=1000)


def _ensure_membership(db: Session, event_id: str, user_id: str) -> EventMembership:
    membership = db.execute(
        select(EventMembership).where(
            EventMembership.event_id == event_id,
            EventMembership.user_id == user_id,
            EventMembership.status == "active",
        )
    ).scalar_one_or_none()
    if membership is None:
        raise AppError("Please join and confirm this event first.", status_code=403, code="membership_required")
    return membership


def _authorized_photo_ids_for_attendee(db: Session, event_id: str, user_id: str) -> set[str]:
    """Return photo IDs an attendee is authorized to view/download (matched or non-biometric minor browse)."""
    matched_ids = {
        row[0]
        for row in db.execute(
            select(SearchResult.photo_id)
            .join(SearchSession, SearchSession.id == SearchResult.search_session_id)
            .where(
                SearchSession.user_id == user_id,
                SearchSession.event_id == event_id,
                SearchResult.is_reported_false_match.is_(False),
            )
        ).all()
    }
    if matched_ids:
        return matched_ids

    # Check if user is in minor/non-biometric browse mode for this event
    non_bio = db.execute(
        select(ConsentRecord).where(
            ConsentRecord.user_id == user_id,
            ConsentRecord.event_id == event_id,
            ConsentRecord.consent_type == "non_biometric_browse",
            ConsentRecord.withdrawn_at.is_(None),
        )
    ).scalar_one_or_none()
    if non_bio is not None:
        return {
            row[0]
            for row in db.execute(
                select(Photo.id).where(
                    Photo.event_id == event_id,
                    Photo.deleted_at.is_(None),
                    Photo.upload_status == "uploaded",
                )
            ).all()
        }
    return set()


@router.post("/events/join")
def join_event(
    payload: JoinEventRequest,
    user: User = Depends(require_roles("attendee", "super_admin")),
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

    if event.access_mode == "passcode":
        if not payload.passcode or not event.access_passcode_hash or not verify_passcode(payload.passcode, event.access_passcode_hash):
            raise AppError("Valid event passcode is required.", status_code=403, code="invalid_passcode")

    now = datetime.now(timezone.utc)
    membership = db.execute(
        select(EventMembership).where(
            EventMembership.event_id == event.id,
            EventMembership.user_id == user.id,
        )
    ).scalar_one_or_none()

    if membership is None:
        membership = EventMembership(
            event_id=event.id,
            user_id=user.id,
            joined_via=payload.joined_via,
            status="active",
            last_accessed_at=now,
        )
        db.add(membership)
    else:
        membership.status = "active"
        membership.last_accessed_at = now

    consent = db.execute(
        select(ConsentRecord)
        .where(
            ConsentRecord.user_id == user.id,
            ConsentRecord.event_id == event.id,
            ConsentRecord.withdrawn_at.is_(None),
        )
        .order_by(desc(ConsentRecord.created_at))
        .limit(1)
    ).scalar_one_or_none()

    db.commit()
    return {
        "event": {
            "id": event.id,
            "public_code": event.public_code,
            "title": event.title,
            "description": event.description,
            "category": event.category,
            "event_date": event.event_date.isoformat() if event.event_date else None,
            "location": event.location,
            "allow_downloads": event.allow_downloads,
            "allow_zip_downloads": event.allow_zip_downloads,
            "watermark_enabled": event.watermark_enabled,
            "total_photos": event.total_photos,
            "processed_photos": event.processed_photos,
        },
        "consent": {
            "has_record": consent is not None,
            "consent_type": consent.consent_type if consent else None,
            "is_adult_confirmed": consent.is_adult_confirmed if consent else user.is_adult_declared,
            "consent_granted": consent.consent_granted if consent else False,
        },
    }


@router.get("/events")
def list_joined_events(
    user: User = Depends(require_roles("attendee", "super_admin")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Event, EventMembership)
        .join(EventMembership, EventMembership.event_id == Event.id)
        .where(
            EventMembership.user_id == user.id,
            EventMembership.status == "active",
            Event.deleted_at.is_(None),
        )
        .order_by(desc(EventMembership.last_accessed_at))
    ).all()

    events_out = []
    for event, membership in rows:
        consent = db.execute(
            select(ConsentRecord)
            .where(
                ConsentRecord.user_id == user.id,
                ConsentRecord.event_id == event.id,
                ConsentRecord.withdrawn_at.is_(None),
            )
            .order_by(desc(ConsentRecord.created_at))
            .limit(1)
        ).scalar_one_or_none()
        events_out.append(
            {
                "id": event.id,
                "public_code": event.public_code,
                "title": event.title,
                "category": event.category,
                "location": event.location,
                "event_date": event.event_date.isoformat() if event.event_date else None,
                "total_photos": event.total_photos,
                "processed_photos": event.processed_photos,
                "allow_downloads": event.allow_downloads,
                "allow_zip_downloads": event.allow_zip_downloads,
                "joined_at": membership.created_at.isoformat(),
                "consent_type": consent.consent_type if consent else None,
                "is_adult_confirmed": consent.is_adult_confirmed if consent else None,
            }
        )
    return {"events": events_out}


@router.post("/events/{event_id}/consent")
def record_consent(
    event_id: str,
    payload: ConsentRequest,
    request: Request,
    user: User = Depends(require_roles("attendee", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    _ensure_membership(db, event.id, user.id)
    now = datetime.now(timezone.utc)

    # Withdraw any previous active consent record for this event
    old_consents = db.execute(
        select(ConsentRecord).where(
            ConsentRecord.user_id == user.id,
            ConsentRecord.event_id == event.id,
            ConsentRecord.withdrawn_at.is_(None),
        )
    ).scalars().all()
    for c in old_consents:
        c.withdrawn_at = now

    user.is_adult_declared = payload.is_adult_confirmed
    consent_type = (
        "biometric_event_matching"
        if (payload.is_adult_confirmed and payload.consent_granted)
        else "non_biometric_browse"
    )
    record = ConsentRecord(
        user_id=user.id,
        event_id=event.id,
        consent_type=consent_type,
        consent_version=payload.consent_version,
        is_adult_confirmed=payload.is_adult_confirmed,
        consent_granted=payload.consent_granted,
        consented_at=now,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("User-Agent", "")[:500],
    )
    db.add(record)
    db.add(
        ActivityLog(
            actor_user_id=user.id,
            event_id=event.id,
            action=f"consent.{consent_type}",
            resource_type="consent_record",
            resource_id=record.id,
        )
    )
    db.commit()
    db.refresh(record)

    return {
        "consent_id": record.id,
        "consent_type": record.consent_type,
        "is_adult_confirmed": record.is_adult_confirmed,
        "consent_granted": record.consent_granted,
        "biometric_eligible": bool(payload.is_adult_confirmed and payload.consent_granted),
    }


@router.post("/events/{event_id}/consent/withdraw")
def withdraw_consent(
    event_id: str,
    user: User = Depends(require_roles("attendee", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    now = datetime.now(timezone.utc)

    consents = db.execute(
        select(ConsentRecord).where(
            ConsentRecord.user_id == user.id,
            ConsentRecord.event_id == event.id,
            ConsentRecord.withdrawn_at.is_(None),
        )
    ).scalars().all()
    for c in consents:
        c.withdrawn_at = now
        c.consent_granted = False

    sessions = db.execute(
        select(SearchSession).where(
            SearchSession.user_id == user.id,
            SearchSession.event_id == event.id,
        )
    ).scalars().all()
    for s in sessions:
        db.delete(s)

    db.add(
        ActivityLog(
            actor_user_id=user.id,
            event_id=event.id,
            action="consent.withdrawn",
            resource_type="event",
            resource_id=event.id,
        )
    )
    db.commit()
    return {"message": "Consent withdrawn and event search records removed."}


@router.post("/events/{event_id}/search")
async def search_with_selfie(
    event_id: str,
    selfie: UploadFile = File(...),
    user: User = Depends(require_roles("attendee", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    if is_event_expired(event):
        raise AppError("This event gallery has expired.", status_code=410, code="event_expired")
    _ensure_membership(db, event.id, user.id)

    rate_limiter.check_or_raise(f"search:user:{user.id}", limit=15, window_seconds=900)

    consent = db.execute(
        select(ConsentRecord)
        .where(
            ConsentRecord.user_id == user.id,
            ConsentRecord.event_id == event.id,
            ConsentRecord.withdrawn_at.is_(None),
        )
        .order_by(desc(ConsentRecord.created_at))
        .limit(1)
    ).scalar_one_or_none()

    if consent is None:
        raise AppError(
            "Explicit informed consent is required before searching.",
            status_code=403,
            code="consent_required",
        )
    if not consent.is_adult_confirmed:
        raise AppError(
            "Biometric facial matching is disabled for users under 18. Please use the non-biometric album browser.",
            status_code=403,
            code="minor_biometric_prohibited",
        )
    if consent.consent_type != "biometric_event_matching" or not consent.consent_granted:
        raise AppError(
            "Biometric matching consent was not granted. Use non-biometric album browsing.",
            status_code=403,
            code="biometric_consent_not_granted",
        )

    mime = (selfie.content_type or "").lower().strip()
    if mime not in ALLOWED_MIME_TYPES:
        fname = (selfie.filename or "").lower()
        if fname.endswith((".jpg", ".jpeg")):
            mime = "image/jpeg"
        elif fname.endswith(".png"):
            mime = "image/png"
        elif fname.endswith(".webp"):
            mime = "image/webp"
    if mime not in ALLOWED_MIME_TYPES:
        raise AppError("Selfie must be JPG, PNG, or WebP.", status_code=400, code="unsupported_media_type")

    selfie_bytes = await selfie.read()
    if len(selfie_bytes) > MAX_FILE_SIZE_BYTES:
        raise AppError("Selfie file too large.", status_code=400, code="invalid_file_size")
    validate_and_inspect_image(selfie_bytes)

    settings = get_settings()
    session = SearchSession(
        user_id=user.id,
        event_id=event.id,
        consent_id=consent.id,
        search_mode="biometric_selfie",
        status="queued",
        progress_pct=5,
        threshold_used=settings.ai_similarity_threshold,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    run_attendee_search_sync(session.id, selfie_bytes)

    db.refresh(session)
    if session.status == "failed":
        raise AppError(
            session.error_message or "Selfie matching failed.",
            status_code=422,
            code="selfie_match_failed",
        )

    return _serialize_search_session(session, db, user.id)


def _serialize_search_session(session: SearchSession, db: Session, user_id: str) -> dict:
    results = db.execute(
        select(SearchResult, Photo)
        .join(Photo, Photo.id == SearchResult.photo_id)
        .where(
            SearchResult.search_session_id == session.id,
            SearchResult.is_reported_false_match.is_(False),
            Photo.deleted_at.is_(None),
        )
        .order_by(desc(SearchResult.similarity_score))
    ).all()

    fav_photo_ids = {
        row[0]
        for row in db.execute(
            select(Favorite.photo_id).where(
                Favorite.user_id == user_id,
                Favorite.event_id == session.event_id,
            )
        ).all()
    }

    settings = get_settings()
    matches = []
    for sr, photo in results:
        thumb_url = (
            storage_service.create_signed_download_url(photo.thumbnail_key)
            if photo.thumbnail_key
            else storage_service.create_signed_download_url(photo.storage_key)
        )
        matches.append(
            {
                "search_result_id": sr.id,
                "photo_id": photo.id,
                "original_filename": photo.original_filename,
                "width": photo.width,
                "height": photo.height,
                "similarity_score": sr.similarity_score,
                "confidence_label": sr.confidence_label,
                "is_favorite": photo.id in fav_photo_ids,
                "thumbnail_url": thumb_url,
                "download_url": f"{settings.api_base_url}{settings.api_prefix}/attendees/photos/{photo.id}/download",
                "created_at": photo.created_at.isoformat(),
            }
        )

    return {
        "search_session": {
            "id": session.id,
            "event_id": session.event_id,
            "status": session.status,
            "progress_pct": session.progress_pct,
            "total_candidates": session.total_candidates,
            "matches_found": len(matches),
            "threshold_used": session.threshold_used,
            "temp_selfie_purged_at": session.temp_selfie_purged_at.isoformat()
            if session.temp_selfie_purged_at
            else None,
            "completed_at": session.completed_at.isoformat() if session.completed_at else None,
            "created_at": session.created_at.isoformat(),
        },
        "matches": matches,
    }


@router.get("/searches/{search_session_id}")
def get_search_session(
    search_session_id: str,
    user: User = Depends(require_roles("attendee", "super_admin")),
    db: Session = Depends(get_db),
):
    session = db.execute(
        select(SearchSession).where(SearchSession.id == search_session_id)
    ).scalar_one_or_none()
    if session is None or (user.role != "super_admin" and session.user_id != user.id):
        raise AppError("Search session not found", status_code=404, code="search_not_found")
    return _serialize_search_session(session, db, user.id)


@router.get("/searches")
def list_my_search_history(
    user: User = Depends(require_roles("attendee", "super_admin")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(SearchSession, Event)
        .join(Event, Event.id == SearchSession.event_id)
        .where(SearchSession.user_id == user.id)
        .order_by(desc(SearchSession.created_at))
        .limit(50)
    ).all()
    return {
        "searches": [
            {
                "id": s.id,
                "event_id": s.event_id,
                "event_title": ev.title,
                "event_code": ev.public_code,
                "status": s.status,
                "matches_found": s.matches_found,
                "temp_selfie_purged_at": s.temp_selfie_purged_at.isoformat()
                if s.temp_selfie_purged_at
                else None,
                "created_at": s.created_at.isoformat(),
            }
            for s, ev in rows
        ]
    }


@router.get("/events/{event_id}/browse")
def non_biometric_browse(
    event_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    user: User = Depends(require_roles("attendee", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    _ensure_membership(db, event.id, user.id)

    consent = db.execute(
        select(ConsentRecord).where(
            ConsentRecord.user_id == user.id,
            ConsentRecord.event_id == event.id,
            ConsentRecord.withdrawn_at.is_(None),
        )
    ).scalar_one_or_none()
    if consent is None:
        raise AppError("Please complete event consent/age confirmation first.", status_code=403, code="consent_required")

    filters = [
        Photo.event_id == event.id,
        Photo.deleted_at.is_(None),
        Photo.upload_status == "uploaded",
    ]
    total = db.execute(select(func.count(Photo.id)).where(*filters)).scalar_one()
    photos = (
        db.execute(
            select(Photo)
            .where(*filters)
            .order_by(desc(Photo.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    fav_ids = {
        r[0]
        for r in db.execute(
            select(Favorite.photo_id).where(Favorite.user_id == user.id, Favorite.event_id == event.id)
        ).all()
    }
    settings = get_settings()
    return {
        "mode": "non_biometric_browse",
        "page": page,
        "page_size": page_size,
        "total": total,
        "photos": [
            {
                "photo_id": p.id,
                "original_filename": p.original_filename,
                "width": p.width,
                "height": p.height,
                "is_favorite": p.id in fav_ids,
                "thumbnail_url": storage_service.create_signed_download_url(
                    p.thumbnail_key or p.storage_key
                ),
                "download_url": f"{settings.api_base_url}{settings.api_prefix}/attendees/photos/{p.id}/download",
            }
            for p in photos
        ],
    }


@router.get("/gallery")
def get_personal_gallery(
    event_id: Optional[str] = Query(default=None),
    favorites_only: bool = Query(default=False),
    user: User = Depends(require_roles("attendee", "super_admin")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(SearchResult, Photo, Event)
        .join(SearchSession, SearchSession.id == SearchResult.search_session_id)
        .join(Photo, Photo.id == SearchResult.photo_id)
        .join(Event, Event.id == SearchResult.event_id)
        .where(
            SearchSession.user_id == user.id,
            SearchResult.is_reported_false_match.is_(False),
            Photo.deleted_at.is_(None),
            Event.deleted_at.is_(None),
        )
        .order_by(desc(SearchResult.similarity_score))
    )
    if event_id:
        stmt = stmt.where(SearchResult.event_id == event_id)

    rows = db.execute(stmt).all()
    fav_ids = {
        r[0]
        for r in db.execute(select(Favorite.photo_id).where(Favorite.user_id == user.id)).all()
    }
    settings = get_settings()
    seen_photos: set[str] = set()
    items = []
    for sr, photo, ev in rows:
        if photo.id in seen_photos:
            continue
        seen_photos.add(photo.id)
        is_fav = photo.id in fav_ids
        if favorites_only and not is_fav:
            continue
        items.append(
            {
                "search_result_id": sr.id,
                "photo_id": photo.id,
                "event_id": ev.id,
                "event_title": ev.title,
                "original_filename": photo.original_filename,
                "similarity_score": sr.similarity_score,
                "confidence_label": sr.confidence_label,
                "is_favorite": is_fav,
                "allow_downloads": ev.allow_downloads,
                "allow_zip_downloads": ev.allow_zip_downloads,
                "thumbnail_url": storage_service.create_signed_download_url(
                    photo.thumbnail_key or photo.storage_key
                ),
                "download_url": f"{settings.api_base_url}{settings.api_prefix}/attendees/photos/{photo.id}/download",
            }
        )
    return {"total": len(items), "photos": items}


@router.post("/results/{search_result_id}/report-false-match")
def report_false_match(
    search_result_id: str,
    payload: FalseMatchReportRequest,
    user: User = Depends(require_roles("attendee", "super_admin")),
    db: Session = Depends(get_db),
):
    sr = db.execute(
        select(SearchResult)
        .join(SearchSession, SearchSession.id == SearchResult.search_session_id)
        .where(SearchResult.id == search_result_id, SearchSession.user_id == user.id)
    ).scalar_one_or_none()
    if sr is None:
        raise AppError("Search result not found", status_code=404, code="not_found")
    sr.is_reported_false_match = True
    sr.false_match_reason = payload.reason
    db.commit()
    return {"message": "False match reported and removed from your personal gallery."}


@router.post("/favorites/{photo_id}", status_code=status.HTTP_201_CREATED)
def add_favorite(
    photo_id: str,
    user: User = Depends(require_roles("attendee", "super_admin")),
    db: Session = Depends(get_db),
):
    photo = db.execute(
        select(Photo).where(Photo.id == photo_id, Photo.deleted_at.is_(None))
    ).scalar_one_or_none()
    if photo is None:
        raise AppError("Photo not found", status_code=404, code="photo_not_found")
    authorized = _authorized_photo_ids_for_attendee(db, photo.event_id, user.id)
    if photo.id not in authorized:
        raise AppError("Not authorized for this photo", status_code=403, code="forbidden")

    existing = db.execute(
        select(Favorite).where(Favorite.user_id == user.id, Favorite.photo_id == photo.id)
    ).scalar_one_or_none()
    if existing is None:
        db.add(Favorite(user_id=user.id, event_id=photo.event_id, photo_id=photo.id))
        db.commit()
    return {"favorited": True, "photo_id": photo.id}


@router.delete("/favorites/{photo_id}")
def remove_favorite(
    photo_id: str,
    user: User = Depends(require_roles("attendee", "super_admin")),
    db: Session = Depends(get_db),
):
    fav = db.execute(
        select(Favorite).where(Favorite.user_id == user.id, Favorite.photo_id == photo_id)
    ).scalar_one_or_none()
    if fav is not None:
        db.delete(fav)
        db.commit()
    return {"favorited": False, "photo_id": photo_id}


@router.get("/photos/{photo_id}/download")
def download_single_photo(
    photo_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    photo = db.execute(
        select(Photo).where(Photo.id == photo_id, Photo.deleted_at.is_(None))
    ).scalar_one_or_none()
    if photo is None:
        raise AppError("Photo not found", status_code=404, code="photo_not_found")
    event = get_event_or_404(db, photo.event_id)

    if user.role == "attendee":
        if not event.allow_downloads:
            raise AppError("Downloads are disabled for this event", status_code=403, code="downloads_disabled")
        authorized = _authorized_photo_ids_for_attendee(db, event.id, user.id)
        if photo.id not in authorized:
            raise AppError("You are not authorized to download this photograph", status_code=403, code="forbidden")

    raw_bytes = storage_service.get_bytes(photo.storage_key)
    content_type = photo.content_type
    if event.watermark_enabled and user.role == "attendee":
        profile = db.execute(
            select(PhotographerProfile).where(PhotographerProfile.user_id == event.owner_id)
        ).scalar_one_or_none()
        wm_text = event.watermark_text_override or (profile.watermark_text if profile else None) or "MOMENTRA AI"
        opacity = profile.watermark_opacity if profile else 35
        raw_bytes = apply_watermark_bytes(raw_bytes, wm_text, opacity_pct=opacity)
        content_type = "image/jpeg"

    db.add(
        Download(
            user_id=user.id,
            event_id=event.id,
            photo_id=photo.id,
            download_type="single",
            photo_count=1,
            ip_address=request.client.host if request.client else None,
        )
    )
    event.total_downloads += 1
    db.commit()

    return Response(
        content=raw_bytes,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{photo.original_filename}"'},
    )


@router.post("/events/{event_id}/download-zip")
def download_zip_archive(
    event_id: str,
    payload: ZipDownloadRequest,
    request: Request,
    user: User = Depends(require_roles("attendee", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    if not event.allow_downloads or not event.allow_zip_downloads:
        raise AppError("ZIP downloads are disabled for this event", status_code=403, code="zip_disabled")

    if user.role == "attendee":
        authorized = _authorized_photo_ids_for_attendee(db, event.id, user.id)
        unauthorized = [pid for pid in payload.photo_ids if pid not in authorized]
        if unauthorized:
            raise AppError("One or more requested photos are not authorized for download", status_code=403, code="forbidden")

    photos = db.execute(
        select(Photo).where(
            Photo.event_id == event.id,
            Photo.id.in_(payload.photo_ids),
            Photo.deleted_at.is_(None),
        )
    ).scalars().all()
    if not photos:
        raise AppError("No valid photos found to package", status_code=404, code="no_photos")

    profile = (
        db.execute(
            select(PhotographerProfile).where(PhotographerProfile.user_id == event.owner_id)
        ).scalar_one_or_none()
        if event.watermark_enabled
        else None
    )

    spool = tempfile.SpooledTemporaryFile(max_size=16 * 1024 * 1024)
    used_names: dict[str, int] = {}
    with zipfile.ZipFile(spool, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in photos:
            data = storage_service.get_bytes(p.storage_key)
            if event.watermark_enabled and user.role == "attendee":
                wm_text = event.watermark_text_override or (profile.watermark_text if profile else None) or "MOMENTRA AI"
                opacity = profile.watermark_opacity if profile else 35
                data = apply_watermark_bytes(data, wm_text, opacity_pct=opacity)
            name = p.original_filename
            if name in used_names:
                used_names[name] += 1
                name = f"{used_names[name]}_{name}"
            else:
                used_names[name] = 0
            zf.writestr(name, data)

    spool.seek(0)
    db.add(
        Download(
            user_id=user.id,
            event_id=event.id,
            photo_id=None,
            download_type="zip",
            photo_count=len(photos),
            ip_address=request.client.host if request.client else None,
        )
    )
    event.total_downloads += len(photos)
    db.commit()

    def _stream_spool():
        try:
            while True:
                chunk = spool.read(256 * 1024)
                if not chunk:
                    break
                yield chunk
        finally:
            spool.close()

    return StreamingResponse(
        _stream_spool(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{event.public_code}-photos.zip"'},
    )


@router.post("/data-deletion")
def request_biometric_deletion(
    payload: DataDeletionPayload,
    user: User = Depends(require_roles("attendee", "super_admin")),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    if payload.scope not in {"event_biometrics", "all_biometrics"}:
        raise AppError("Invalid deletion scope", status_code=400, code="invalid_scope")
    if payload.scope == "event_biometrics" and not payload.event_id:
        raise AppError("event_id is required for event_biometrics scope", status_code=400, code="event_id_required")

    consent_stmt = select(ConsentRecord).where(
        ConsentRecord.user_id == user.id, ConsentRecord.withdrawn_at.is_(None)
    )
    search_stmt = select(SearchSession).where(SearchSession.user_id == user.id)
    if payload.scope == "event_biometrics" and payload.event_id:
        consent_stmt = consent_stmt.where(ConsentRecord.event_id == payload.event_id)
        search_stmt = search_stmt.where(SearchSession.event_id == payload.event_id)

    for c in db.execute(consent_stmt).scalars().all():
        c.withdrawn_at = now
        c.consent_granted = False
    for s in db.execute(search_stmt).scalars().all():
        db.delete(s)

    req = DataDeletionRequest(
        user_id=user.id,
        scope=payload.scope,
        event_id=payload.event_id,
        reason=payload.reason,
        status="completed",
        processed_at=now,
    )
    db.add(req)
    db.commit()
    return {"request_id": req.id, "status": "completed", "message": "Biometric search records and consents purged."}
