"""Celery worker tasks delegating cleanly to the shared MOMENTRA AI vision & storage pipeline."""

import sys
from pathlib import Path

from celery import Celery

# Allow importing shared `app.*` modules from sibling `apps/api` when running in monorepo
API_ROOT = Path(__file__).resolve().parents[1] / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.services.pipeline import process_photo_job  # noqa: E402

settings = get_settings()

celery_app = Celery(
    "momentra_worker",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_default_retry_delay=10,
)


@celery_app.task(name="worker.process_photo", bind=True, max_retries=3)
def process_photo_task(self, photo_id: str) -> dict:
    try:
        process_photo_job(photo_id)
        return {"photo_id": photo_id, "status": "completed"}
    except Exception as exc:
        raise self.retry(exc=exc, countdown=2**self.request.retries * 5)
