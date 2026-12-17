"""Database engine, session management, and declarative base."""

import os
from typing import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def _build_engine() -> Engine:
    url = settings.database_url
    if url.startswith("sqlite"):
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=FULL")
            cursor.execute("PRAGMA busy_timeout=15000")
            cursor.close()

        return engine

    is_serverless = bool(os.environ.get("VERCEL"))
    return create_engine(
        url,
        pool_size=3 if is_serverless else settings.db_pool_size,
        max_overflow=5 if is_serverless else settings.db_max_overflow,
        pool_pre_ping=True,
        pool_recycle=300 if is_serverless else 1800,
    )


engine = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_health() -> dict:
    """Execute a live query to verify database connectivity and dialect."""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
        dialect = engine.dialect.name
        pgvector_enabled = False
        if dialect == "postgresql":
            res = conn.execute(
                text("SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname = 'vector')")
            ).scalar()
            pgvector_enabled = bool(res)
    return {
        "connected": True,
        "dialect": dialect,
        "pgvector_enabled": pgvector_enabled,
    }
