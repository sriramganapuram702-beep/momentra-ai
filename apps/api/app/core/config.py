"""Application settings loaded from environment variables with strict validation."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[4]
API_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), str(API_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "MOMENTRA AI"
    app_version: str = "0.1.0"
    environment: str = "development"  # development | staging | production
    api_prefix: str = "/api/v1"
    api_base_url: str = "http://localhost:8000"
    frontend_url: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Security & Auth
    secret_key: str = "dev-only-insecure-change-me-in-production-momentra-ai-64chars"
    session_cookie_name: str = "momentra_session"
    session_ttl_hours: int = 168
    otp_expiry_seconds: int = 300
    otp_resend_cooldown_seconds: int = 60
    otp_max_attempts: int = 5
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    # Database
    database_url: str = f"sqlite:///{(API_DIR / 'momentra_local.db').as_posix()}"
    db_pool_size: int = 20
    db_max_overflow: int = 10

    # Redis & Celery
    celery_worker_enabled: bool = False
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    # Email OTP
    email_provider: str = "smtp"  # resend | smtp | webhook
    resend_api_key: str = ""
    email_from: str = "MOMENTRA AI <no-reply@momentra.ai>"
    email_webhook_url: str = ""
    email_webhook_secret: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True

    # Object Storage
    storage_provider: str = "local"  # s3 | local
    local_storage_path: str = str((API_DIR / "storage").as_posix())
    s3_bucket_name: str = "momentra-media"
    s3_region: str = "auto"
    s3_endpoint_url: str = ""
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    presigned_url_expiry_seconds: int = 900

    # AI Engine
    ai_model_name: str = "opencv-yunet-sface"
    ai_model_version: str = "2.0.0-sface"
    ai_similarity_threshold: float = 0.36
    ai_min_face_size_px: int = 20
    ai_selfie_retention_minutes: int = 5

    # Payments
    payment_provider: str = "stripe"  # stripe | razorpay
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""

    # Admin Bootstrap
    initial_super_admin_email: str = ""

    @property
    def cors_origin_list(self) -> List[str]:
        raw = self.cors_origins.strip()
        if raw.startswith("["):
            import json

            try:
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return [str(o).strip() for o in parsed if str(o).strip()]
            except Exception:
                pass
        return [origin.strip() for origin in raw.split(",") if origin.strip()]

    @property
    def use_s3_storage(self) -> bool:
        return self.storage_provider == "s3" and bool(
            self.aws_access_key_id.strip() and self.aws_secret_access_key.strip()
        )

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        val = v.strip()
        if val.startswith("postgres://"):
            return "postgresql+psycopg://" + val[len("postgres://") :]
        if val.startswith("postgresql://"):
            return "postgresql+psycopg://" + val[len("postgresql://") :]
        return val

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v: str) -> str:
        allowed = {"development", "staging", "production", "test"}
        val = v.lower().strip()
        if val not in allowed:
            raise ValueError(f"environment must be one of {allowed}")
        return val


@lru_cache
def get_settings() -> Settings:
    return Settings()
