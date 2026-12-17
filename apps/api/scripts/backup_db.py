"""Online database backup utility supporting SQLite (.backup API) and PostgreSQL (pg_dump)."""

import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import get_settings  # noqa: E402


def run_backup() -> Path:
    settings = get_settings()
    backup_dir = API_ROOT / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    if settings.database_url.startswith("sqlite:///"):
        db_path = Path(settings.database_url.replace("sqlite:///", "", 1))
        if not db_path.is_absolute():
            db_path = (API_ROOT / db_path).resolve()
        dest = backup_dir / f"momentra_{stamp}.db"
        with sqlite3.connect(str(db_path)) as src, sqlite3.connect(str(dest)) as dst:
            src.backup(dst)
        print(f"SQLite hot backup created: {dest}")
        return dest

    if settings.is_postgres:
        dest = backup_dir / f"momentra_{stamp}.sql"
        pg_url = settings.database_url.replace("postgresql+psycopg://", "postgresql://")
        subprocess.run(["pg_dump", pg_url, "-f", str(dest)], check=True)
        print(f"PostgreSQL backup created: {dest}")
        return dest

    raise RuntimeError(f"Unsupported database URL for backup: {settings.database_url}")


if __name__ == "__main__":
    run_backup()
