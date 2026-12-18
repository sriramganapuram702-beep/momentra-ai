"""Bulk photo upload initiation, direct signed storage endpoints, gallery listing, retry, and deletion."""

import mimetypes
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.models.events import Event
from app.models.photos import Photo
from app.models.saas import ActivityLog, Subscription, SubscriptionPlan
from app.models.users import PhotographerProfile, User
from app.services.event_access import assert_event_permission, get_event_or_404
from app.services.pipeline import enqueue_photo_processing, process_photo_job
from app.services.storage import (
    ALLOWED_MIME_TYPES,
    MAX_FILE_SIZE_BYTES,
    storage_service,
    verify_local_token,
)

router = APIRouter(prefix="/photos", tags=["Photos"])


class UploadFileDescriptor(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str
    file_size_bytes: int = Field(gt=0, le=MAX_FILE_SIZE_BYTES)
    file_hash_sha256: str = Field(min_length=64, max_length=64)
    album_id: Optional[str] = None


class InitiateBulkUploadRequest(BaseModel):
    files: List[UploadFileDescriptor] = Field(min_length=1, max_length=1000)


class CompleteBulkUploadRequest(BaseModel):
    photo_ids: List[str] = Field(min_length=1, max_length=1000)


class BulkDeleteRequest(BaseModel):
    photo_ids: List[str] = Field(min_length=1, max_length=1000)


def _serialize_photo(photo: Photo) -> dict:
    thumb_url = (
        storage_service.create_signed_download_url(photo.thumbnail_key)
        if photo.thumbnail_key
        else storage_service.create_signed_download_url(photo.storage_key)
    )
    return {
        "id": photo.id,
        "event_id": photo.event_id,
        "album_id": photo.album_id,
        "original_filename": photo.original_filename,
        "content_type": photo.content_type,
        "file_size_bytes": photo.file_size_bytes,
        "width": photo.width,
        "height": photo.height,
        "upload_status": photo.upload_status,
        "processing_status": photo.processing_status,
        "processing_error": photo.processing_error,
        "faces_detected_count": photo.faces_detected_count,
        "quality_score": photo.quality_score,
        "ai_tags": photo.ai_tags_json or [],
        "thumbnail_url": thumb_url,
        "original_url": storage_service.create_signed_download_url(
            photo.storage_key, filename=photo.original_filename
        ),
        "created_at": photo.created_at.isoformat(),
    }


@router.post("/events/{event_id}/uploads/initiate")
def initiate_bulk_uploads(
    event_id: str,
    payload: InitiateBulkUploadRequest,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    assert_event_permission(db, event, user, "upload_photos")

    # Enforce storage & per-event photo limits
    owner_profile = db.execute(
        select(PhotographerProfile).where(PhotographerProfile.user_id == event.owner_id)
    ).scalar_one_or_none()
    sub = db.execute(
        select(Subscription)
        .where(Subscription.user_id == event.owner_id, Subscription.status == "active")
        .order_by(desc(Subscription.created_at))
        .limit(1)
    ).scalar_one_or_none()
    plan = (
        db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id)).scalar_one_or_none()
        if sub
        else None
    )

    incoming_bytes = sum(f.file_size_bytes for f in payload.files)
    if plan and owner_profile:
        if owner_profile.storage_used_bytes + incoming_bytes > plan.max_storage_bytes:
            raise AppError(
                "Storage quota exceeded for your current plan. Please upgrade or remove unused media.",
                status_code=403,
                code="storage_quota_exceeded",
            )
        if event.total_photos + len(payload.files) > plan.max_photos_per_event:
            raise AppError(
                f"Event photo limit ({plan.max_photos_per_event}) exceeded for your {plan.name} plan.",
                status_code=403,
                code="event_photo_limit_exceeded",
            )

    existing_hashes = {
        row[0]: row[1]
        for row in db.execute(
            select(Photo.file_hash_sha256, Photo.id).where(
                Photo.event_id == event.id,
                Photo.deleted_at.is_(None),
                Photo.upload_status == "uploaded",
            )
        ).all()
    }
    seen_in_batch: set[str] = set()
    upload_items = []

    for item in payload.files:
        mime = item.content_type.lower().strip()
        if mime not in ALLOWED_MIME_TYPES:
            raise AppError(
                f"Unsupported file type '{item.content_type}' for {item.filename}. Allowed: JPG, JPEG, PNG, WebP.",
                status_code=400,
                code="unsupported_media_type",
            )
        sha = item.file_hash_sha256.lower()
        if sha in existing_hashes or sha in seen_in_batch:
            upload_items.append(
                {
                    "filename": item.filename,
                    "is_duplicate": True,
                    "existing_photo_id": existing_hashes.get(sha),
                }
            )
            continue

        seen_in_batch.add(sha)
        photo_id = str(uuid.uuid4())
        ext = ALLOWED_MIME_TYPES[mime]
        storage_key = f"events/{event.id}/originals/{photo_id}{ext}"

        photo = Photo(
            id=photo_id,
            event_id=event.id,
            album_id=item.album_id,
            uploaded_by_id=user.id,
            storage_key=storage_key,
            original_filename=item.filename,
            content_type=mime,
            file_size_bytes=item.file_size_bytes,
            file_hash_sha256=sha,
            upload_status="pending",
            processing_status="queued",
        )
        db.add(photo)
        presigned = storage_service.create_presigned_upload(storage_key, mime)
        upload_items.append(
            {
                "filename": item.filename,
                "is_duplicate": False,
                "photo_id": photo_id,
                "storage_key": storage_key,
                "upload": presigned,
            }
        )

    db.commit()
    return {"items": upload_items}


@router.put("/storage/upload")
async def local_signed_upload(
    request: Request,
    key: str = Query(...),
    exp: int = Query(...),
    sig: str = Query(...),
):
    if not verify_local_token(key, "put", exp, sig):
        raise AppError("Invalid or expired upload signature", status_code=403, code="invalid_signature")
    body = await request.body()
    if len(body) == 0 or len(body) > MAX_FILE_SIZE_BYTES:
        raise AppError("Invalid uploaded file size", status_code=400, code="invalid_file_size")
    content_type = request.headers.get("Content-Type", "application/octet-stream")
    storage_service.put_bytes(key, body, content_type=content_type)
    return {"uploaded": True, "key": key, "bytes": len(body)}


@router.get("/storage/object")
def local_signed_download(
    key: str = Query(...),
    exp: int = Query(...),
    sig: str = Query(...),
    filename: Optional[str] = Query(default=None),
):
    if not verify_local_token(key, "get", exp, sig):
        raise AppError("Invalid or expired download link", status_code=403, code="invalid_signature")
    data = storage_service.get_bytes(key)
    guessed, _ = mimetypes.guess_type(key)
    headers = {}
    if filename:
        headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return Response(content=data, media_type=guessed or "application/octet-stream", headers=headers)


@router.post("/events/{event_id}/uploads/complete")
def complete_bulk_uploads(
    event_id: str,
    payload: CompleteBulkUploadRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    assert_event_permission(db, event, user, "upload_photos")

    photos = db.execute(
        select(Photo).where(
            Photo.event_id == event.id,
            Photo.id.in_(payload.photo_ids),
            Photo.deleted_at.is_(None),
        )
    ).scalars().all()

    completed_ids: List[str] = []
    added_bytes = 0
    for photo in photos:
        if not storage_service.exists(photo.storage_key):
            photo.upload_status = "failed"
            photo.processing_status = "failed"
            photo.processing_error = "Uploaded object missing from storage"
            continue
        if photo.upload_status != "uploaded":
            photo.upload_status = "uploaded"
            added_bytes += photo.file_size_bytes
        completed_ids.append(photo.id)

    db.flush()
    event.total_photos = db.execute(
        select(func.count(Photo.id)).where(
            Photo.event_id == event.id,
            Photo.deleted_at.is_(None),
            Photo.upload_status == "uploaded",
        )
    ).scalar_one()

    if added_bytes > 0:
        profile = db.execute(
            select(PhotographerProfile).where(PhotographerProfile.user_id == event.owner_id)
        ).scalar_one_or_none()
        if profile is not None:
            profile.storage_used_bytes += added_bytes

    db.add(
        ActivityLog(
            actor_user_id=user.id,
            event_id=event.id,
            action="photos.uploaded",
            resource_type="event",
            resource_id=event.id,
            metadata_json={"count": len(completed_ids)},
        )
    )
    db.commit()

    dispatch_mode = "none"
    for pid in completed_ids:
        dispatch_mode = enqueue_photo_processing(pid, background_tasks=background_tasks)

    return {
        "queued_count": len(completed_ids),
        "photo_ids": completed_ids,
        "queue_backend": dispatch_mode,
    }


@router.get("/events/{event_id}/status")
def get_event_processing_status(
    event_id: str,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    assert_event_permission(db, event, user)

    counts = {
        status_name: cnt
        for status_name, cnt in db.execute(
            select(Photo.processing_status, func.count(Photo.id))
            .where(
                Photo.event_id == event.id,
                Photo.deleted_at.is_(None),
                Photo.upload_status == "uploaded",
            )
            .group_by(Photo.processing_status)
        ).all()
    }
    return {
        "event_id": event.id,
        "total_uploaded": sum(counts.values()),
        "queued": counts.get("queued", 0),
        "processing": counts.get("processing", 0),
        "completed": counts.get("completed", 0),
        "failed": counts.get("failed", 0),
        "total_faces": event.total_faces,
    }


@router.get("/events/{event_id}")
def list_event_photos(
    event_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    album_id: Optional[str] = Query(default=None),
    processing_status: Optional[str] = Query(default=None),
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    assert_event_permission(db, event, user)

    filters = [
        Photo.event_id == event.id,
        Photo.deleted_at.is_(None),
        Photo.upload_status == "uploaded",
    ]
    if album_id:
        filters.append(Photo.album_id == album_id)
    if processing_status:
        filters.append(Photo.processing_status == processing_status)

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
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "photos": [_serialize_photo(p) for p in photos],
    }


@router.post("/events/{event_id}/retry")
def retry_failed_photos(
    event_id: str,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    assert_event_permission(db, event, user, "upload_photos")

    failed = db.execute(
        select(Photo).where(
            Photo.event_id == event.id,
            Photo.deleted_at.is_(None),
            Photo.upload_status == "uploaded",
            Photo.processing_status == "failed",
        )
    ).scalars().all()

    retried_ids = []
    for photo in failed:
        photo.processing_status = "queued"
        photo.processing_error = None
        retried_ids.append(photo.id)
    db.commit()

    for pid in retried_ids:
        enqueue_photo_processing(pid, background_tasks=background_tasks)
    return {"retried_count": len(retried_ids)}


@router.post("/events/{event_id}/reindex")
def reindex_event_photos(
    event_id: str,
    force: bool = Query(default=False),
    limit: int = Query(default=25, ge=1, le=100),
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    """Upgrade uploaded event photos to the active deep-neural YuNet + SFace face index."""
    event = get_event_or_404(db, event_id)
    assert_event_permission(db, event, user, "upload_photos")
    settings = get_settings()

    filters = [
        Photo.event_id == event.id,
        Photo.deleted_at.is_(None),
        Photo.upload_status == "uploaded",
    ]
    if not force:
        filters.append(Photo.model_version != settings.ai_model_version)

    targets = [
        row[0]
        for row in db.execute(select(Photo.id).where(*filters).limit(limit)).all()
    ]
    for pid in targets:
        process_photo_job(pid, force_reindex=True)

    remaining = db.execute(
        select(func.count(Photo.id)).where(
            Photo.event_id == event.id,
            Photo.deleted_at.is_(None),
            Photo.upload_status == "uploaded",
            Photo.model_version != settings.ai_model_version,
        )
    ).scalar_one()

    return {
        "reindexed_count": len(targets),
        "remaining_legacy_count": remaining,
        "model_version": settings.ai_model_version,
    }


@router.delete("/events/{event_id}/bulk-delete")
def bulk_delete_photos(
    event_id: str,
    payload: BulkDeleteRequest,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    event = get_event_or_404(db, event_id)
    assert_event_permission(db, event, user, "delete_photos")

    photos = db.execute(
        select(Photo).where(
            Photo.event_id == event.id,
            Photo.id.in_(payload.photo_ids),
            Photo.deleted_at.is_(None),
        )
    ).scalars().all()

    now = datetime.now(timezone.utc)
    reclaimed_bytes = 0
    for photo in photos:
        photo.deleted_at = now
        reclaimed_bytes += photo.file_size_bytes
        storage_service.delete_object(photo.storage_key)
        storage_service.delete_object(photo.thumbnail_key)

    db.flush()
    event.total_photos = db.execute(
        select(func.count(Photo.id)).where(
            Photo.event_id == event.id,
            Photo.deleted_at.is_(None),
            Photo.upload_status == "uploaded",
        )
    ).scalar_one()

    if reclaimed_bytes > 0:
        profile = db.execute(
            select(PhotographerProfile).where(PhotographerProfile.user_id == event.owner_id)
        ).scalar_one_or_none()
        if profile is not None:
            profile.storage_used_bytes = max(0, profile.storage_used_bytes - reclaimed_bytes)

    db.commit()
    return {"deleted_count": len(photos)}


@router.delete("/{photo_id}", status_code=status.HTTP_200_OK)
def delete_single_photo(
    photo_id: str,
    user: User = Depends(require_roles("photographer", "super_admin")),
    db: Session = Depends(get_db),
):
    photo = db.execute(
        select(Photo).where(Photo.id == photo_id, Photo.deleted_at.is_(None))
    ).scalar_one_or_none()
    if photo is None:
        raise AppError("Photo not found", status_code=404, code="photo_not_found")
    event = get_event_or_404(db, photo.event_id)
    assert_event_permission(db, event, user, "delete_photos")

    photo.deleted_at = datetime.now(timezone.utc)
    storage_service.delete_object(photo.storage_key)
    storage_service.delete_object(photo.thumbnail_key)
    event.total_photos = max(0, event.total_photos - 1)
    if photo.upload_status == "uploaded" and photo.file_size_bytes > 0:
        profile = db.execute(
            select(PhotographerProfile).where(PhotographerProfile.user_id == event.owner_id)
        ).scalar_one_or_none()
        if profile is not None:
            profile.storage_used_bytes = max(0, profile.storage_used_bytes - photo.file_size_bytes)
    db.commit()
    return {"message": "Photo deleted."}
