"""SQLAlchemy database engine and session management (SQLite offline default / optional PostgreSQL)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

_ROOT = Path(__file__).resolve().parents[2]


def resolve_database_url() -> str:
    """Resolve DATABASE_URL with offline SQLite default and serverless /tmp fallback."""
    explicit = os.getenv("DATABASE_URL") or os.getenv("FIRELINE_DATABASE_URL")
    if explicit:
        return explicit
    if os.getenv("VERCEL"):
        db_path = Path(tempfile.gettempdir()) / "fireline.db"
    else:
        data_dir = _ROOT / "backend" / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        db_path = data_dir / "fireline.db"
    return f"sqlite:///{db_path.as_posix()}"


class Base(DeclarativeBase):
    pass


_ENGINES: dict[str, tuple] = {}


def get_engine_and_session():
    """Return cached (engine, SessionLocal) for current resolved database URL."""
    url = resolve_database_url()
    if url not in _ENGINES:
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        engine = create_engine(url, connect_args=connect_args, future=True)
        from backend.app import models_db  # noqa: F401

        Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
        _ENGINES[url] = (engine, SessionLocal)
    return _ENGINES[url]


def init_db() -> None:
    """Ensure tables exist and seed reference metadata once per URL."""
    _, SessionLocal = get_engine_and_session()
    from backend.app.seed import ensure_seeded

    with SessionLocal() as db:
        ensure_seeded(db)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a transactional SQLAlchemy session."""
    init_db()
    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
