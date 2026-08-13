"""PostgreSQL engine, sessions, and schema bootstrap for user auth."""

from __future__ import annotations

import logging
import re
from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from app.auth.models import Base
from app.config import DATABASE_URL

logger = logging.getLogger("photon.auth")

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def _sqlalchemy_url(raw: str) -> str:
    url = raw.strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and "+psycopg" not in url and "+psycopg2" not in url:
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def ensure_database_exists(database_url: str) -> None:
    """Create the PostgreSQL database named in DATABASE_URL if it is missing."""
    url = make_url(_sqlalchemy_url(database_url))
    db_name = url.database
    if not db_name or not re.fullmatch(r"[A-Za-z0-9_]+", db_name):
        raise RuntimeError("DATABASE_URL must include a simple database name")

    admin_url = url.set(database="postgres")
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT", pool_pre_ping=True)
    try:
        with admin_engine.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": db_name},
            ).scalar()
            if exists:
                logger.info("PostgreSQL database %s already exists", db_name)
                return
            conn.execute(text(f'CREATE DATABASE "{db_name}"'))
            logger.info("Created PostgreSQL database %s", db_name)
    finally:
        admin_engine.dispose()


def get_engine() -> Engine:
    global _engine, _SessionLocal
    if _engine is None:
        _engine = create_engine(
            _sqlalchemy_url(DATABASE_URL),
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
        )
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
    return _engine


def get_session() -> Session:
    if _SessionLocal is None:
        get_engine()
    assert _SessionLocal is not None
    return _SessionLocal()


def session_dep() -> Generator[Session, None, None]:
    session = get_session()
    try:
        yield session
    finally:
        session.close()


def init_auth_db() -> None:
    """Create the photon database (if needed) and auth tables."""
    ensure_database_exists(DATABASE_URL)
    engine = get_engine()
    Base.metadata.create_all(engine)
    logger.info("Auth tables ready on %s", make_url(_sqlalchemy_url(DATABASE_URL)).database)
