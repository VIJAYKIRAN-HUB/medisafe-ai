"""
MediSafe AI — Health & Liveness Route
Module: src/api/routes/health.py

Provides non-clinical health and system readiness monitoring.
SAFETY INVARIANT:
- Does NOT execute any clinical analysis, ML inference, or prescription processing.
- Does NOT leak internal server filesystem paths, environment secrets, or hardware details.
"""

import os
from fastapi import APIRouter, Response, status
from sqlalchemy import text
from src.api.schemas import HealthResponse
from src.db.database import get_db_session
from src.api.dependencies import get_safety_engine
from src.storage.file_storage import FileStorageService

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, summary="System Health & Readiness Probe")
def get_health() -> HealthResponse:
    """
    Returns service health status and component availability indicators.
    Does NOT execute clinical inference and does not depend on external services.
    """
    return HealthResponse(
        status="ok",
        service="medisafe-ai",
        phase4="available",
        phase5="available"
    )


@router.get("/ready", summary="System Readiness Probe")
def get_ready(response: Response):
    """
    Readiness probe verifying operational state of core dependencies (database, models, storage).
    Fails with HTTP 503 if any required dependency is unavailable.
    Does NOT leak internal credentials, connection strings, or server paths.
    """
    db_ready = True
    try:
        session = get_db_session()
        session.execute(text("SELECT 1"))
        session.close()
    except Exception:
        db_ready = False

    safety_ready = True
    try:
        engine = get_safety_engine()
        if engine is None:
            safety_ready = False
    except Exception:
        safety_ready = False

    storage_ready = True
    try:
        storage = FileStorageService()
        storage_ready = storage.base_dir.exists() and os.access(storage.base_dir, os.W_OK)
    except Exception:
        storage_ready = False

    all_ready = db_ready and safety_ready and storage_ready
    if not all_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {
        "status": "ready" if all_ready else "degraded",
        "service": "medisafe-ai",
        "checks": {
            "database": "ok" if db_ready else "error",
            "safety_engine": "ok" if safety_ready else "error",
            "storage": "ok" if storage_ready else "error"
        },
        "database": "connected" if db_ready else "disconnected",
        "phase4": "available" if safety_ready else "unavailable",
        "phase5": "available",
        "storage": "available" if storage_ready else "unavailable"
    }
