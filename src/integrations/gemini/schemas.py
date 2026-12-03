"""
MediSafe AI — Gemini Schemas & Data Contracts
Module: src/integrations/gemini/schemas.py

Pydantic schemas governing structured prompt inputs, structured JSON model outputs,
reconciliation telemetry, and API status categorization.
"""

from enum import Enum
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field


class GeminiStatus(str, Enum):
    """Observable availability status of the Google Gemini API."""
    LIVE = "LIVE"
    RATE_LIMITED = "RATE_LIMITED"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    AUTH_FAILURE = "AUTH_FAILURE"
    TIMEOUT = "TIMEOUT"
    API_UNAVAILABLE = "API_UNAVAILABLE"
    DISABLED = "DISABLED"


class GeminiConfidenceRating(str, Enum):
    """
    Gemini's self-reported confidence level.
    SAFETY INVARIANT: Strictly labeled as self-reported confidence; never described as accuracy.
    """
    HIGH = "HIGH"
    MODERATE = "MODERATE"
    LOW = "LOW"


class GeminiPairInput(BaseModel):
    """
    Structured, de-identified clinical payload provided to Gemini for a medication pair.
    SAFETY INVARIANT: Never contains patient identifiers, raw OCR, or internal secrets.
    """
    pair_id: str
    drug_a: str
    drug_b: str
    existing_engine_result: str
    confidence: str
    evidence_status: str
    model_probability: Optional[float] = None
    uncertainty_level: str = "LOW"
    cold_start: bool = False
    local_ddi_census: Dict[str, Any] = Field(default_factory=dict)
    fda_label_evidence: List[Dict[str, Any]] = Field(default_factory=list)
    rxnorm_concepts: Dict[str, Any] = Field(default_factory=dict)


class GeminiPairAssessment(BaseModel):
    """
    Structured clinical reasoning output from Gemini for an individual medication pair.
    Validated strictly against this Pydantic model before presentation.
    """
    pair_id: str
    drug_a: str
    drug_b: str
    assessment: Optional[str] = Field(
        default=None,
        description="Clinical severity assessment: CRITICAL | ADVISORY | REVIEW | NO_DOCUMENTED_INTERACTION. Null on Gemini failure."
    )
    existing_engine_result: str = Field(..., description="Deterministic Phase 4 baseline finding")
    gemini_agreement: Optional[bool] = Field(
        default=None,
        description="Whether Gemini concurs with Phase 4 SafetyEngine. Null on Gemini failure."
    )
    assessment_source: str = Field(
        default="GEMINI",
        description="Source of the assessment: 'GEMINI' if AI reasoning succeeded, or 'PHASE4_FALLBACK' if Gemini failed."
    )
    confidence_rating: Optional[GeminiConfidenceRating] = Field(
        default=None,
        description="Gemini self-reported confidence. Not to be confused with clinical accuracy. Null on Gemini failure."
    )
    reasoning_summary: str = Field(..., description="Concise evidence-based clinical reasoning rationale or fallback notice")
    evidence_used: List[str] = Field(default_factory=list, description="List of evidence items referenced")
    uncertainty: str = Field(default="LOW", description="Assessed uncertainty level")
    pharmacological_mechanism: Optional[str] = Field(None, description="PK/PD biochemical interaction mechanism")
    inconsistencies_detected: List[str] = Field(default_factory=list, description="Contradictions between sources")
    evidence_gaps_identified: List[str] = Field(default_factory=list, description="Missing clinical parameters")
    requires_professional_review: bool = Field(
        default=True,
        description="Professional clinician review is mandatory across all evaluations."
    )


class GeminiTelemetry(BaseModel):
    """
    Observable operational telemetry for the Gemini API call.
    Includes exact measured latency, model name, and HTTP status.
    """
    status: GeminiStatus
    model_used: str
    latency_ms: float = 0.0
    timestamp: str
    error_category: Optional[str] = None
    http_status: Optional[int] = None
    raw_error_message: Optional[str] = None


class GeminiRegimenAssessment(BaseModel):
    """
    Regimen-level multi-agent consensus and reasoning summary.
    Combines individual pair evaluations with operational telemetry.
    """
    telemetry: GeminiTelemetry
    overall_consensus: Optional[str] = Field(default=None, description="Regimen consensus, or null if Gemini unavailable")
    regimen_agreement: Optional[bool] = Field(default=None, description="Regimen-level agreement, or null if Gemini unavailable")
    assessment_source: str = Field(
        default="GEMINI",
        description="Source of the regimen assessment: 'GEMINI' or 'PHASE4_FALLBACK'"
    )
    pair_assessments: Dict[str, GeminiPairAssessment] = Field(default_factory=dict)
    regimen_summary: str = ""
    limitations: List[str] = Field(default_factory=list)
    disclaimer: str = (
        "Gemini AI reasoning serves as an assistive explainability and consensus layer. "
        "It does NOT replace the authoritative Phase 4 clinical decision engine or DailyMed census. "
        "Absence of evidence does NOT establish clinical safety. Clinician review is mandatory."
    )
