"""Object storage abstraction (S3/R2 presigned URLs + signed local storage) and Pillow imaging helpers."""

import hashlib
import hmac
import io
import time
from pathlib import Path
from typing import Any, Optional, Tuple

from PIL import ExifTags, Image, ImageDraw, ImageOps

from app.core.config import get_settings
from app.core.errors import AppError

ALLOWED_MIME_TYPES = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/pjpeg": ".jpg",
    "image/png": ".png",
    "image/x-png": ".png",
    "image/webp": ".webp",
}
MAX_FILE_SIZE_BYTES = 100 * 1024 * 1024  # 100 MB per photo (102,400 KB)


def _sign_local_token(key: str, action: str, expires_at: int) -> str:
    settings = get_settings()
    msg = f"{action}:{key}:{expires_at}".encode("utf-8")
    return hmac.new(settings.secret_key.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_local_token(key: str, action: str, expires_at: int, sig: str) -> bool:
    if expires_at < int(time.time()):
        return False
    expected = _sign_local_token(key, action, expires_at)
    return hmac.compare_digest(expected, sig)


class StorageService:
    """Handles direct-upload URLs, signed downloads, and binary persistence."""

    def __init__(self) -> None:
        self._s3 = None

    def _get_s3_client(self):
        if self._s3 is None:
            import boto3
            from botocore.config import Config

            settings = get_settings()
            cfg_kwargs: dict[str, Any] = {
                "signature_version": "s3v4",
                "s3": {"addressing_style": "path"},
            }
            try:
                s3_config = Config(
                    **cfg_kwargs,
                    request_checksum_calculation="when_required",
                    response_checksum_validation="when_required",
                )
            except TypeError:
                s3_config = Config(**cfg_kwargs)

            kwargs: dict[str, Any] = {
                "region_name": settings.s3_region,
                "aws_access_key_id": settings.aws_access_key_id,
                "aws_secret_access_key": settings.aws_secret_access_key,
                "config": s3_config,
            }
            if settings.s3_endpoint_url.strip():
                kwargs["endpoint_url"] = settings.s3_endpoint_url.strip()
            self._s3 = boto3.client("s3", **kwargs)
        return self._s3

    def _local_path(self, key: str) -> Path:
        settings = get_settings()
        base = Path(settings.local_storage_path).resolve()
        target = (base / key).resolve()
        if not str(target).startswith(str(base)):
            raise AppError("Invalid storage key", status_code=400, code="invalid_storage_key")
        return target

    def create_presigned_upload(self, key: str, content_type: str) -> dict:
        settings = get_settings()
        ttl = settings.presigned_url_expiry_seconds
        if settings.use_s3_storage:
            client = self._get_s3_client()
            url = client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": settings.s3_bucket_name,
                    "Key": key,
                    "ContentType": content_type,
                },
                ExpiresIn=ttl,
            )
            return {"method": "PUT", "url": url, "headers": {"Content-Type": content_type}}

        exp = int(time.time()) + ttl
        sig = _sign_local_token(key, "put", exp)
        url = f"{settings.api_base_url}{settings.api_prefix}/photos/storage/upload?key={key}&exp={exp}&sig={sig}"
        return {"method": "PUT", "url": url, "headers": {"Content-Type": content_type}}

    def create_signed_download_url(self, key: str, filename: Optional[str] = None) -> str:
        settings = get_settings()
        ttl = settings.presigned_url_expiry_seconds
        if settings.use_s3_storage:
            client = self._get_s3_client()
            params: dict[str, Any] = {"Bucket": settings.s3_bucket_name, "Key": key}
            if filename:
                params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
            return client.generate_presigned_url("get_object", Params=params, ExpiresIn=ttl)

        exp = int(time.time()) + ttl
        sig = _sign_local_token(key, "get", exp)
        disp = f"&filename={filename}" if filename else ""
        return f"{settings.api_base_url}{settings.api_prefix}/photos/storage/object?key={key}&exp={exp}&sig={sig}{disp}"

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        settings = get_settings()
        if settings.use_s3_storage:
            client = self._get_s3_client()
            client.put_object(
                Bucket=settings.s3_bucket_name,
                Key=key,
                Body=data,
                ContentType=content_type,
            )
            return

        path = self._local_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get_bytes(self, key: str) -> bytes:
        settings = get_settings()
        if settings.use_s3_storage:
            client = self._get_s3_client()
            obj = client.get_object(Bucket=settings.s3_bucket_name, Key=key)
            return obj["Body"].read()

        path = self._local_path(key)
        if not path.exists():
            raise AppError("Stored media file not found", status_code=404, code="media_not_found")
        return path.read_bytes()

    def exists(self, key: str) -> bool:
        settings = get_settings()
        if settings.use_s3_storage:
            try:
                self._get_s3_client().head_object(Bucket=settings.s3_bucket_name, Key=key)
                return True
            except Exception:
                return False
        return self._local_path(key).exists()

    def delete_object(self, key: Optional[str]) -> None:
        if not key:
            return
        settings = get_settings()
        if settings.use_s3_storage:
            try:
                self._get_s3_client().delete_object(Bucket=settings.s3_bucket_name, Key=key)
            except Exception:
                pass
            return
        path = self._local_path(key)
        if path.exists():
            path.unlink(missing_ok=True)


storage_service = StorageService()


def validate_and_inspect_image(raw_bytes: bytes) -> Tuple[int, int, dict[str, Any], bytes]:
    """Validate image integrity, extract EXIF + dimensions, and produce a 640px JPEG thumbnail."""
    if len(raw_bytes) == 0 or len(raw_bytes) > MAX_FILE_SIZE_BYTES:
        raise AppError("Image size must be between 1 byte and 35 MB.", status_code=400, code="invalid_file_size")

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img:
            oriented = ImageOps.exif_transpose(img)
            width, height = oriented.size
            exif_dict: dict[str, Any] = {}
            raw_exif = img.getexif()
            if raw_exif:
                for tag_id, val in raw_exif.items():
                    tag_name = ExifTags.TAGS.get(tag_id, str(tag_id))
                    if tag_name in {"Make", "Model", "DateTimeOriginal", "LensModel", "ISOSpeedRatings", "FNumber"}:
                        exif_dict[tag_name] = str(val)

            thumb = oriented.convert("RGB")
            thumb.thumbnail((640, 640), Image.Resampling.LANCZOS)
            thumb_buf = io.BytesIO()
            thumb.save(thumb_buf, format="JPEG", quality=82, optimize=True)
            return width, height, exif_dict, thumb_buf.getvalue()
    except AppError:
        raise
    except Exception as exc:
        raise AppError(f"Invalid or corrupted image file: {exc}", status_code=400, code="invalid_image")


def apply_watermark_bytes(raw_bytes: bytes, watermark_text: str, opacity_pct: int = 35) -> bytes:
    """Render a subtle diagonal studio watermark on a copy of the image without mutating the original."""
    with Image.open(io.BytesIO(raw_bytes)) as img:
        base = ImageOps.exif_transpose(img).convert("RGBA")
        overlay = Image.new("RGBA", base.size, (255, 255, 255, 0))
        draw = ImageDraw.Draw(overlay)
        alpha = max(20, min(220, int((opacity_pct / 100.0) * 255)))
        text = watermark_text.strip() or "MOMENTRA AI"
        step_x = max(220, base.width // 3)
        step_y = max(160, base.height // 4)
        for y in range(40, base.height, step_y):
            for x in range(40, base.width, step_x):
                draw.text((x, y), text, fill=(255, 255, 255, alpha))
        merged = Image.alpha_composite(base, overlay).convert("RGB")
        out = io.BytesIO()
        merged.save(out, format="JPEG", quality=92)
        return out.getvalue()
