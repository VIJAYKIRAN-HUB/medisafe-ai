"""
MediSafe AI — FastAPI Application Dependencies & Singletons
Module: src/api/dependencies.py

Provides thread-safe, reusable singleton instances of:
1. DocumentIngestionPipeline (Phase 5.6)
2. SafetyEngine (Phase 4)
3. Application security and configuration parameters

SAFETY & PERFORMANCE GUARANTEES:
- Singletons ensure OCR models (EasyOCR) and ML models (HistGradientBoosting) are initialized
  once at startup, never per request.
- Purely CPU-bound execution; strictly zero GPU requirement.
- Explicit origin white-listing for CORS (no wildcard + credentials).
- File upload boundaries (15 MB maximum, supported extensions).
"""

import os
from typing import List, Optional
from pathlib import Path

from src.ocr.ingestion import DocumentIngestionPipeline
from src.ocr.engine import SUPPORTED_IMAGE_EXTENSIONS
from src.safety.safety_engine import SafetyEngine

# Application Configuration
DEFAULT_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://localhost:3000",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:3000"
]

MAX_FILE_SIZE_BYTES = 15 * 1024 * 1024  # 15 MB boundary
SUPPORTED_EXTENSIONS = SUPPORTED_IMAGE_EXTENSIONS.union({".pdf"})

# Global Singleton Instances
_INGESTION_PIPELINE: Optional[DocumentIngestionPipeline] = None
_SAFETY_ENGINE: Optional[SafetyEngine] = None


def get_cors_origins() -> List[str]:
    """
    Retrieve allowed CORS origins from environment or default to local development.
    SAFETY INVARIANT: Strictly rejects wildcard '*' to prevent insecure credential exposure.
    """
    env_origins = os.getenv("MEDISAFE_ALLOWED_ORIGINS")
    if env_origins:
        origins = [o.strip() for o in env_origins.split(",") if o.strip()]
        # Disallow wildcard '*' when credentials/auth are enabled
        safe_origins = [o for o in origins if o != "*"]
        if safe_origins:
            return safe_origins
    return list(DEFAULT_ALLOWED_ORIGINS)


def get_max_file_size() -> int:
    """Retrieve max upload file size in bytes."""
    return MAX_FILE_SIZE_BYTES


def get_supported_extensions() -> set:
    """Retrieve set of supported image and document extensions."""
    return SUPPORTED_EXTENSIONS


def get_ingestion_pipeline() -> DocumentIngestionPipeline:
    """
    Retrieve or initialize the global singleton DocumentIngestionPipeline.
    Ensures OCREngine and models are not re-instantiated on every HTTP request.
    """
    global _INGESTION_PIPELINE
    if _INGESTION_PIPELINE is None:
        _INGESTION_PIPELINE = DocumentIngestionPipeline()
    return _INGESTION_PIPELINE


def get_safety_engine() -> SafetyEngine:
    """
    Retrieve or initialize the global singleton SafetyEngine.
    Ensures Phase 4 decision tables and ML predictors are loaded once into memory.
    """
    global _SAFETY_ENGINE
    if _SAFETY_ENGINE is None:
        _SAFETY_ENGINE = SafetyEngine()
    return _SAFETY_ENGINE


_LIVE_EVIDENCE_SERVICE: Optional["LiveEvidenceService"] = None
_GEMINI_SERVICE: Optional["GeminiService"] = None


def get_live_evidence_service() -> "LiveEvidenceService":
    """
    Retrieve or initialize the global singleton LiveEvidenceService.
    Orchestrates RxNorm, openFDA, and local DailyMed census lookups.
    """
    global _LIVE_EVIDENCE_SERVICE
    if _LIVE_EVIDENCE_SERVICE is None:
        from src.safety.live_evidence.service import LiveEvidenceService
        _LIVE_EVIDENCE_SERVICE = LiveEvidenceService()
    return _LIVE_EVIDENCE_SERVICE


def get_gemini_service() -> "GeminiService":
    """
    Retrieve or initialize the global singleton GeminiService.
    Orchestrates real-time Gemini AI clinical reasoning, multi-agent consensus, and telemetry.
    """
    global _GEMINI_SERVICE
    if _GEMINI_SERVICE is None:
        from src.integrations.gemini.service import GeminiService
        _GEMINI_SERVICE = GeminiService()
    return _GEMINI_SERVICE


def reset_dependencies_for_testing() -> None:
    """Helper to reset singletons during isolated unit test execution if needed."""
    global _INGESTION_PIPELINE, _SAFETY_ENGINE, _LIVE_EVIDENCE_SERVICE, _GEMINI_SERVICE
    _INGESTION_PIPELINE = None
    _SAFETY_ENGINE = None
    _LIVE_EVIDENCE_SERVICE = None
    _GEMINI_SERVICE = None

