"""Health and readiness endpoints verifying live database and subsystem state."""

from datetime import datetime, timezone

from fastapi import APIRouter, Response, status
from sqlalchemy import inspect

from app.core.config import get_settings
from app.core.database import check_database_health, engine

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("")
def liveness_check():
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/ready")
def readiness_check(response: Response):
    settings = get_settings()
    try:
        db_status = check_database_health()
        table_count = len(inspect(engine).get_table_names())
    except Exception as exc:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "degraded",
            "database": {"connected": False, "error": str(exc)},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    email_configured = bool(
        settings.resend_api_key.strip()
        or (settings.smtp_host.strip() and settings.smtp_user.strip() and settings.smtp_password)
    )
    storage_configured = (
        settings.storage_provider == "local"
        or bool(settings.aws_access_key_id and settings.aws_secret_access_key)
    )

    return {
        "status": "ready",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "database": {
            **db_status,
            "registered_tables": table_count,
        },
        "subsystems": {
            "storage_provider": settings.storage_provider,
            "storage_configured": storage_configured,
            "email_provider": settings.email_provider,
            "email_configured": email_configured,
            "ai_model": settings.ai_model_name,
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
