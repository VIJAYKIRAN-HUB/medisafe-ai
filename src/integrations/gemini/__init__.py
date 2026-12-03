"""
MediSafe AI — Google Gemini Integration Package
Module: src/integrations/gemini/__init__.py

Exposes the production-grade Gemini AI reasoning and reconciliation service.
Integrates as an additive explainability and multi-agent consensus layer around
Phase 4 SafetyEngine and Phase 11 Live Evidence.
"""

from src.integrations.gemini.client import GeminiClient
from src.integrations.gemini.service import GeminiService
from src.integrations.gemini.schemas import (
    GeminiStatus,
    GeminiPairAssessment,
    GeminiRegimenAssessment,
    GeminiTelemetry
)

__all__ = [
    "GeminiClient",
    "GeminiService",
    "GeminiStatus",
    "GeminiPairAssessment",
    "GeminiRegimenAssessment",
    "GeminiTelemetry",
]
