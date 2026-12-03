"""
MediSafe AI — Database Session & Transaction Management Utilities
Module: src/db/session.py
"""

from contextlib import contextmanager
from typing import Generator
from sqlalchemy.orm import Session
from src.db.database import get_session_factory, get_engine


@contextmanager
def transaction_scope(session: Session = None) -> Generator[Session, None, None]:
    """
    Provide a transactional scope around a series of database operations.
    Commits on success, automatically rolls back on any error, and leaves session open or closes it.
    """
    is_local_session = False
    if session is None:
        factory = get_session_factory()
        session = factory()
        is_local_session = True

    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        if is_local_session:
            session.close()
