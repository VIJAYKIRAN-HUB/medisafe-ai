"""
MediSafe AI — FastAPI Application Factory & Server Entrypoint
Module: src/api/app.py

Exposes the validated MediSafe AI prescription ingestion and clinical safety copilot pipeline.

SAFETY AND COMPLIANCE GUARANTEES:
1. Zero Clinical Decision Logic in API Layer: All decision-making is delegated to Phase 4 SafetyEngine.
2. Strict Handoff Gate: Only valid, fully resolved candidates (phase4_eligible == True) reach Phase 4.
3. Zero Stack Trace Leaks: All exceptions return clean, structured JSON errors with unique request IDs.
4. Safe CORS: Environment-configurable origin white-listing; never combines '*' with credentials.
5. Reusable Singletons: Ingestion and Safety engines initialized once at application lifecycle startup.
6. Temporary File Safety: Uploaded prescription files are bounded at 15MB and stored in controlled storage.

Run command:
    uvicorn src.api.app:app --reload
"""

import uuid
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.api.dependencies import (
    get_cors_origins,
    get_ingestion_pipeline,
    get_safety_engine
)
from src.api.schemas import ErrorResponse
from src.api.routes import health, analyze, audit, auth, review, history
from src.db.database import init_db, is_production_mode

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("medisafe.api")

API_TITLE = "MediSafe AI — Medication Safety Decision-Support API"
API_VERSION = "8.0.0"
API_DESCRIPTION = """
### MediSafe AI Backend Service (Phase 8 Production Persistence & Auth)
An assistive medication-safety decision-support API integrating:
- **Phase 5.6 Document Ingestion:** Deterministic multi-page PDF & Image OCR extraction and candidate normalization.
- **Phase 4 Clinical Safety Engine:** Authoritative DailyMed lookup, HistGradientBoosting ML interaction inference, and uncertainty classification.
- **Phase 8 Production Persistence:** PostgreSQL transactional storage, JWT authentication, RBAC, human review queue, and append-only audit trail.

**CLINICAL REGULATORY DISCLAIMER:**
MediSafe AI is an assistive decision-support copilot, NOT an autonomous prescriber, diagnostic tool, or dosage recommender.
Absence of a documented interaction does not guarantee clinical safety.
All therapy decisions mandate professional clinical review by a licensed healthcare provider.
Clinical responsibility rests solely with the attending healthcare professional.
"""


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Lifespan context manager for application startup and shutdown.
    Pre-warms singletons once at application startup to ensure sub-millisecond route latency,
    and initializes relational database tables in development mode.
    """
    logger.info("Initializing MediSafe AI backend singletons (Phase 4 SafetyEngine & Phase 5 Ingestion Pipeline)...")
    _ = get_safety_engine()
    _ = get_ingestion_pipeline()
    
    try:
        if not is_production_mode():
            init_db()
            logger.info("Database schema verified on application startup (development mode).")
        else:
            logger.info("Production mode detected: Database schema is managed via Alembic migrations ('alembic upgrade head').")
    except Exception as e:
        logger.warning(f"Database schema initialization notice: {e}")

    logger.info("MediSafe AI backend initialization complete. Ready to receive requests.")
    yield
    logger.info("Shutting down MediSafe AI backend service.")


def create_app() -> FastAPI:
    """FastAPI application factory."""
    app = FastAPI(
        title=API_TITLE,
        version=API_VERSION,
        description=API_DESCRIPTION,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json"
    )

    # Safe CORS configuration
    allowed_origins = get_cors_origins()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    # Exception Handlers: Never leak stack traces or internal server paths
    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        req_id = str(uuid.uuid4())
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(
                request_id=req_id,
                error_type="HTTP_ERROR",
                message=str(exc.detail),
                details=None
            ).model_dump()
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        req_id = str(uuid.uuid4())
        # Format validation error details cleanly
        clean_errors = []
        for err in exc.errors():
            clean_errors.append({
                "loc": err.get("loc"),
                "msg": err.get("msg"),
                "type": err.get("type")
            })
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=ErrorResponse(
                request_id=req_id,
                error_type="VALIDATION_ERROR",
                message="Invalid request payload or schema mismatch.",
                details=clean_errors
            ).model_dump()
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        req_id = str(uuid.uuid4())
        logger.error(f"Unhandled exception on request {req_id}: {type(exc).__name__}: {str(exc)}", exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorResponse(
                request_id=req_id,
                error_type="INTERNAL_SERVER_ERROR",
                message="An internal server error occurred while processing the request. Details logged securely.",
                details=None
            ).model_dump()
        )

    # Register Routers
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(analyze.router)
    app.include_router(review.router)
    app.include_router(history.router)
    app.include_router(audit.router)

    return app


app = create_app()
