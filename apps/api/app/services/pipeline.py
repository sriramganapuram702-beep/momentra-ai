"""Asynchronous photo indexing pipeline and event-scoped AI matching jobs."""

import os
import threading
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import BackgroundTasks
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import logger
from app.models.biometrics import FaceEmbedding, FaceRecord, SearchResult, SearchSession
from app.models.events import Event
from app.models.photos import Photo
from app.services.storage import storage_service, validate_and_inspect_image
from app.services.vision import classify_confidence, cosine_similarity, vision_engine


def process_photo_job(photo_id: str, force_reindex: bool = False) -> None:
    """Process a single uploaded photo: validate, thumbnail, detect faces, store embeddings."""
    settings = get_settings()
    with SessionLocal() as db:
        photo = db.execute(select(Photo).where(Photo.id == photo_id)).scalar_one_or_none()
        if photo is None or photo.deleted_at is not None:
            return
        if not force_reindex and photo.processing_status == "completed" and photo.model_version == settings.ai_model_version:
            return  # Duplicate processing prevention

        photo.processing_status = "processing"
        photo.processing_error = None
        db.commit()

        try:
            raw_bytes = storage_service.get_bytes(photo.storage_key)
            width, height, exif_data, thumb_bytes = validate_and_inspect_image(raw_bytes)

            thumb_key = f"events/{photo.event_id}/thumbnails/{photo.id}.jpg"
            storage_service.put_bytes(thumb_key, thumb_bytes, content_type="image/jpeg")

            faces, img_quality, tags = vision_engine.detect_and_embed(raw_bytes)

            # Clear any stale face records from a prior failed/retried/older-model attempt
            existing_faces = db.execute(
                select(FaceRecord).where(FaceRecord.photo_id == photo.id)
            ).scalars().all()
            for ef in existing_faces:
                db.delete(ef)
            db.flush()

            for face in faces:
                fr = FaceRecord(
                    event_id=photo.event_id,
                    photo_id=photo.id,
                    bbox_json=face.bbox,
                    detection_confidence=face.detection_confidence,
                    quality_score=face.quality_score,
                    is_eligible_for_matching=(
                        face.detection_confidence >= 0.50 and face.quality_score >= 0.08
                    ),
                    model_version=settings.ai_model_version,
                )
                db.add(fr)
                db.flush()

                db.add(
                    FaceEmbedding(
                        event_id=photo.event_id,
                        face_record_id=fr.id,
                        photo_id=photo.id,
                        embedding=face.embedding,
                        embedding_norm=1.0,
                        model_version=settings.ai_model_version,
                    )
                )

            now = datetime.now(timezone.utc)
            photo.width = width
            photo.height = height
            photo.exif_json = exif_data
            photo.thumbnail_key = thumb_key
            photo.quality_score = img_quality
            photo.ai_tags_json = tags
            photo.faces_detected_count = len(faces)
            photo.model_version = settings.ai_model_version
            photo.processing_status = "completed"
            photo.processed_at = now
            db.flush()

            # Recompute event processed & face totals transactionally
            event = db.execute(select(Event).where(Event.id == photo.event_id)).scalar_one_or_none()
            if event is not None:
                event.processed_photos = db.execute(
                    select(func.count(Photo.id)).where(
                        Photo.event_id == event.id,
                        Photo.deleted_at.is_(None),
                        Photo.processing_status == "completed",
                    )
                ).scalar_one()
                event.total_faces = db.execute(
                    select(func.count(FaceRecord.id)).where(FaceRecord.event_id == event.id)
                ).scalar_one()

            db.commit()
            logger.info("Processed photo %s: %d faces detected", photo.id, len(faces))
        except Exception as exc:
            db.rollback()
            with SessionLocal() as err_db:
                p = err_db.execute(select(Photo).where(Photo.id == photo_id)).scalar_one_or_none()
                if p is not None:
                    p.processing_status = "failed"
                    p.processing_error = str(exc)[:1000]
                    p.retry_count += 1
                    err_db.commit()
            logger.exception("Photo processing failed for %s: %s", photo_id, exc)


def enqueue_photo_processing(photo_id: str, background_tasks: Optional[BackgroundTasks] = None) -> str:
    """Dispatch photo job to Celery/Redis when an external worker is enabled, else in-process background worker."""
    settings = get_settings()
    if settings.celery_worker_enabled:
        try:
            import redis
            from celery import Celery

            r = redis.from_url(settings.redis_url, socket_connect_timeout=0.3)
            r.ping()
            celery_client = Celery(
                "momentra_worker",
                broker=settings.celery_broker_url,
                backend=settings.celery_result_backend,
            )
            celery_client.send_task("worker.process_photo", args=[photo_id])
            return "celery"
        except Exception as exc:
            logger.warning("Celery dispatch failed, falling back to in-process worker: %s", exc)

    if os.environ.get("VERCEL"):
        process_photo_job(photo_id)
        return "inline_serverless"
    if background_tasks is not None:
        background_tasks.add_task(process_photo_job, photo_id)
        return "fastapi_background"
    thread = threading.Thread(target=process_photo_job, args=(photo_id,), daemon=True)
    thread.start()
    return "thread_pool"


def run_attendee_search_sync(search_session_id: str, selfie_bytes: bytes) -> None:
    """Execute event-isolated vector search for a consented adult selfie and purge temporary selfie data."""
    settings = get_settings()
    with SessionLocal() as db:
        session = db.execute(
            select(SearchSession).where(SearchSession.id == search_session_id)
        ).scalar_one_or_none()
        if session is None:
            return

        session.status = "processing"
        session.progress_pct = 15
        db.commit()

        try:
            query_vec, selfie_quality = vision_engine.extract_selfie_embedding(selfie_bytes)
            if not query_vec or selfie_quality < 0.08:
                session.status = "failed"
                session.progress_pct = 100
                session.error_message = "No clear face detected in selfie. Please retake in good lighting."
                session.temp_selfie_purged_at = datetime.now(timezone.utc)
                db.commit()
                return

            session.progress_pct = 45
            db.commit()

            threshold = session.threshold_used or settings.ai_similarity_threshold
            review_floor = max(0.28, threshold - 0.06)

            # Seamlessly upgrade any legacy-model photos in this event before vector matching
            stale_photo_ids = [
                row[0]
                for row in db.execute(
                    select(Photo.id)
                    .where(
                        Photo.event_id == session.event_id,
                        Photo.deleted_at.is_(None),
                        Photo.upload_status == "uploaded",
                        Photo.model_version != settings.ai_model_version,
                    )
                    .limit(20)
                ).all()
            ]
            for stale_pid in stale_photo_ids:
                process_photo_job(stale_pid, force_reindex=True)

            # Event-isolated search across eligible embeddings for THIS event & model version
            best_by_photo: dict[str, tuple[float, str]] = {}
            total_candidates = 0
            pgvector_succeeded = False

            if settings.is_postgres:
                try:
                    # pgvector cosine_distance = 1 - cosine_similarity
                    rows = db.execute(
                        select(
                            FaceEmbedding.photo_id,
                            FaceEmbedding.face_record_id,
                            (1 - FaceEmbedding.embedding.cosine_distance(query_vec)).label("sim"),
                        )
                        .where(
                            FaceEmbedding.event_id == session.event_id,
                            FaceEmbedding.model_version == settings.ai_model_version,
                        )
                        .order_by(FaceEmbedding.embedding.cosine_distance(query_vec))
                        .limit(1000)
                    ).all()
                    pgvector_succeeded = True
                    total_candidates = len(rows)
                    for photo_id, face_record_id, sim in rows:
                        score = float(sim)
                        if score >= review_floor:
                            prev = best_by_photo.get(photo_id)
                            if prev is None or score > prev[0]:
                                best_by_photo[photo_id] = (score, face_record_id)
                except Exception as pg_exc:
                    logger.warning("pgvector query fallback to Python similarity: %s", pg_exc)
                    db.rollback()

            if not pgvector_succeeded:
                embeddings = db.execute(
                    select(FaceEmbedding).where(
                        FaceEmbedding.event_id == session.event_id,
                        FaceEmbedding.model_version == settings.ai_model_version,
                    )
                ).scalars().all()
                total_candidates = len(embeddings)
                for emb in embeddings:
                    score = cosine_similarity(query_vec, emb.embedding)
                    if score >= review_floor:
                        prev = best_by_photo.get(emb.photo_id)
                        if prev is None or score > prev[0]:
                            best_by_photo[emb.photo_id] = (score, emb.face_record_id)

            session.progress_pct = 85
            db.commit()

            # Filter out soft-deleted photos and rank matches descending by similarity
            ranked: List[tuple[str, float, str]] = []
            if best_by_photo:
                active_photo_ids = {
                    row[0]
                    for row in db.execute(
                        select(Photo.id).where(
                            Photo.id.in_(list(best_by_photo.keys())),
                            Photo.event_id == session.event_id,
                            Photo.deleted_at.is_(None),
                        )
                    ).all()
                }
                for pid, (score, fr_id) in best_by_photo.items():
                    if pid in active_photo_ids:
                        ranked.append((pid, score, fr_id))
                ranked.sort(key=lambda item: item[1], reverse=True)

            for pid, score, fr_id in ranked:
                db.add(
                    SearchResult(
                        search_session_id=session.id,
                        event_id=session.event_id,
                        photo_id=pid,
                        face_record_id=fr_id,
                        similarity_score=round(score, 4),
                        confidence_label=classify_confidence(score, threshold),
                    )
                )

            now = datetime.now(timezone.utc)
            session.total_candidates = total_candidates
            session.matches_found = len(ranked)
            session.progress_pct = 100
            session.status = "completed"
            session.completed_at = now
            # Purge temporary selfie bytes & reference immediately after embedding/search
            if session.temp_selfie_key:
                storage_service.delete_object(session.temp_selfie_key)
                session.temp_selfie_key = None
            session.temp_selfie_purged_at = now

            event = db.execute(select(Event).where(Event.id == session.event_id)).scalar_one_or_none()
            if event is not None:
                event.total_searches += 1

            db.commit()
        except Exception as exc:
            db.rollback()
            with SessionLocal() as err_db:
                s = err_db.execute(
                    select(SearchSession).where(SearchSession.id == search_session_id)
                ).scalar_one_or_none()
                if s is not None:
                    s.status = "failed"
                    s.progress_pct = 100
                    s.error_message = str(exc)[:500]
                    s.temp_selfie_purged_at = datetime.now(timezone.utc)
                    err_db.commit()
            logger.exception("Attendee search failed for %s: %s", search_session_id, exc)
