"""
MediSafe AI — Phase 8 Database Connection & Session Management
Module: src/db/database.py

Configures production PostgreSQL connection pooling via SQLAlchemy 2.x,
with isolated testing fallback and transactional session lifecycle helpers.
"""

import os
import logging
from typing import Generator, Optional
from pathlib import Path

from sqlalchemy import create_engine, Engine
from sqlalchemy.orm import declarative_base, sessionmaker, Session, DeclarativeBase
from sqlalchemy.pool import StaticPool

logger = logging.getLogger("medisafe.db")

# Default test and development connection strings
DEFAULT_DEV_DATABASE_URL = "sqlite:///data/medisafe_dev.db"
DEFAULT_TEST_DATABASE_URL = "sqlite:///:memory:"

_engine: Optional[Engine] = None
_session_factory: Optional[sessionmaker] = None


class Base(DeclarativeBase):
    """SQLAlchemy 2.0 Base model for all MediSafe AI relational entities."""
    pass


def is_production_mode() -> bool:
    """Determine whether the application is running in production mode."""
    env = os.getenv("MEDISAFE_ENVIRONMENT", os.getenv("ENVIRONMENT", "development")).strip().lower()
    return env in {"production", "prod"}


def get_database_url(is_test: bool = False) -> str:
    """
    Retrieve configured database URL with strict environment variable precedence.
    In production mode, strictly requires an explicit PostgreSQL URL and blocks SQLite.
    Never hard-codes database credentials.
    """
    if is_test:
        return os.getenv("MEDISAFE_TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL)

    if is_production_mode():
        raw_url = os.getenv("MEDISAFE_DATABASE_URL")
        if not raw_url or not raw_url.strip():
            raise RuntimeError(
                "Production configuration error: MEDISAFE_DATABASE_URL environment variable is required "
                "when MEDISAFE_ENVIRONMENT is set to 'production'. Silent fallback to SQLite is strictly prohibited."
            )
        clean_url = raw_url.strip()
        if clean_url.lower().startswith("sqlite"):
            raise RuntimeError(
                "Production configuration error: SQLite is strictly prohibited in production mode. "
                "An explicit PostgreSQL database URL (e.g. postgresql+psycopg://...) must be configured."
            )
        # Normalize Render/Heroku postgres:// scheme for SQLAlchemy 2.x and psycopg3
        if clean_url.startswith("postgres://"):
            clean_url = "postgresql+psycopg://" + clean_url[len("postgres://"):]
        elif clean_url.startswith("postgresql://") and "+psycopg" not in clean_url:
            clean_url = "postgresql+psycopg://" + clean_url[len("postgresql://"):]

        return clean_url

    dev_url = os.getenv("MEDISAFE_DATABASE_URL", DEFAULT_DEV_DATABASE_URL).strip()
    if dev_url.startswith("postgres://"):
        dev_url = "postgresql+psycopg://" + dev_url[len("postgres://"):]
    elif dev_url.startswith("postgresql://") and "+psycopg" not in dev_url:
        dev_url = "postgresql+psycopg://" + dev_url[len("postgresql://"):]
    return dev_url


def create_db_engine(db_url: Optional[str] = None, echo: bool = False, is_test: bool = False) -> Engine:
    """Create a configured SQLAlchemy engine with production safety guards."""
    url = db_url or get_database_url(is_test=is_test)

    if is_production_mode() and not is_test:
        if url.strip().lower().startswith("sqlite"):
            raise RuntimeError(
                "Production configuration error: SQLite is strictly prohibited in production mode. "
                "An explicit PostgreSQL database URL (e.g. postgresql+psycopg://...) must be configured."
            )

    # Configure SQLite in-memory or file-based for tests and development
    if url.startswith("sqlite"):
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool if ":memory:" in url else None,
            echo=echo
        )
    else:
        # PostgreSQL with robust connection pooling
        engine = create_engine(
            url,
            pool_size=10,
            max_overflow=20,
            pool_recycle=3600,
            pool_pre_ping=True,
            echo=echo
        )
    return engine


def get_engine(db_url: Optional[str] = None) -> Engine:
    """Retrieve or lazily initialize the singleton engine."""
    global _engine
    if _engine is None or db_url is not None:
        _engine = create_db_engine(db_url)
    return _engine


def get_session_factory(engine: Optional[Engine] = None) -> sessionmaker:
    """Retrieve or lazily initialize sessionmaker factory."""
    global _session_factory
    eng = engine or get_engine()
    if _session_factory is None or engine is not None:
        _session_factory = sessionmaker(
            bind=eng,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False
        )
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency yielding a transactional database session.
    Automatically rolls back on uncaught exceptions and closes the session.
    """
    factory = get_session_factory()
    session: Session = factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db_session(engine: Optional[Engine] = None) -> Session:
    """Retrieve a direct standalone session (for services / background tasks / tests)."""
    factory = get_session_factory(engine)
    return factory()


def init_db(engine: Optional[Engine] = None) -> None:
    """Create all relational tables defined on Base metadata."""
    eng = engine or get_engine()
    Base.metadata.create_all(bind=eng)
    logger.info("Database schema initialized successfully.")


def reset_db(engine: Optional[Engine] = None) -> None:
    """Drop and recreate all relational tables (for isolated test suites)."""
    eng = engine or get_engine()
    Base.metadata.drop_all(bind=eng)
    Base.metadata.create_all(bind=eng)
    logger.info("Database schema reset successfully.")
