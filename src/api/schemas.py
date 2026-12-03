"""
MediSafe AI — FastAPI Backend Schemas & Data Contracts
Module: src/api/schemas.py

Defines formal, type-safe Pydantic request and response schemas for:
1. Health and liveness checks
2. Manual medication regimen analysis
3. Document / prescription file ingestion and analysis
4. Structured review items (for blocked Phase 4 handoff)
5. Structured pairwise interaction and duplicate findings
6. Audit records and compliance metadata
"""

from typing import Dict, List, Optional, Any, Union
from pydantic import BaseModel, Field
from enum import Enum


class HealthResponse(BaseModel):
    """Health check endpoint response contract."""
    status: str = Field(default="ok", description="Service health status")
    service: str = Field(default="medisafe-ai", description="Service identifier")
    phase4: str = Field(default="available", description="Phase 4 SafetyEngine readiness")
    phase5: str = Field(default="available", description="Phase 5 DocumentIngestionPipeline readiness")


class AnalyzeManualRequest(BaseModel):
    """Manual medication list request payload."""
    input_type: str = Field(default="manual", description="Input type, must be 'manual'")
    medications: List[str] = Field(default_factory=list, description="List of raw medication text strings")
    patient_context: Optional[Dict[str, Any]] = Field(default=None, description="Optional patient contextual data")


class ReviewItem(BaseModel):
    """Structured review item for unresolved, ambiguous, or conflicting candidates."""
    candidate_id: Optional[str] = None
    raw_text: str
    status: str  # UNRESOLVED | AMBIGUOUS | INVALID | CONFLICT
    reason: str
    candidates: List[str] = Field(default_factory=list)
    source_page: Optional[int] = 1


class MedicationOccurrenceResponse(BaseModel):
    """Spatial and text provenance for a single medication token."""
    raw_text: str
    candidate_drug: Optional[str] = None
    strength: Optional[str] = None
    frequency: Optional[str] = None
    source_page: Optional[int] = 1
    ocr_confidence: Optional[float] = None
    resolution_confidence: Optional[float] = None


class ResolvedMedicationResponse(BaseModel):
    """Aggregated canonical medication entity."""
    canonical_name: str
    display_name: Optional[str] = None
    pubchem_cid: Optional[str] = None
    atc_codes: List[str] = Field(default_factory=list)
    occurrence_count: int = 1
    strengths: List[str] = Field(default_factory=list)
    frequencies: List[str] = Field(default_factory=list)
    has_conflict: bool = False
    requires_review: bool = False
    review_reasons: List[str] = Field(default_factory=list)
    occurrences: List[MedicationOccurrenceResponse] = Field(default_factory=list)


class LiveEvidenceItemResponse(BaseModel):
    """Excerpt of structured external evidence with provenance."""
    source: str
    evidence_type: str
    title: str
    summary: str
    source_identifier: Optional[str] = None
    source_url: Optional[str] = None
    retrieved_at: str
    stale: bool = False


class LivePairEvidenceResponse(BaseModel):
    """Live multi-source evidence synthesis for a single medication pair."""
    pair_id: str
    drug_a: str = ""
    drug_b: str = ""
    pair_evidence_status: str
    direct_evidence_found: bool = False
    local_ddi_present: bool = False
    local_ddi_outcomes: List[str] = Field(default_factory=list)
    fda_evidence_items: List[LiveEvidenceItemResponse] = Field(default_factory=list)
    reconciliation_summary: str = ""
    limitations: List[str] = Field(default_factory=list)


class LiveIdentityResponse(BaseModel):
    """External terminology enrichment for a medication concept (e.g. RxNorm)."""
    provider: str = "NLM_RXNORM"
    status: str
    normalized_name: Optional[str] = None
    rxcui: Optional[str] = None
    ingredient_names: List[str] = Field(default_factory=list)
    tty: Optional[str] = None
    retrieved_at: str
    stale: bool = False


class LiveEvidenceRegimenResponse(BaseModel):
    """Regimen-level live knowledge and evidence summary."""
    identities: Dict[str, LiveIdentityResponse] = Field(default_factory=dict)
    pairs: Dict[str, LivePairEvidenceResponse] = Field(default_factory=dict)
    availability: Dict[str, str] = Field(default_factory=dict)
    regimen_limitations: List[str] = Field(default_factory=list)
    disclaimer: str = (
        "Live external evidence from NLM RxNorm and FDA openFDA is provided to assist clinical evaluation. "
        "Lack of a documented interaction in consulted sources does NOT establish clinical safety. "
        "All co-administration decisions mandate professional review by a licensed healthcare provider."
    )


class GeminiPairAssessmentResponse(BaseModel):
    """Structured clinical reasoning and consensus output from Google Gemini."""
    pair_id: str
    drug_a: str
    drug_b: str
    assessment: Optional[str] = None
    existing_engine_result: str
    gemini_agreement: Optional[bool] = None
    assessment_source: str = "GEMINI"  # GEMINI | PHASE4_FALLBACK
    confidence_rating: Optional[str] = None
    reasoning_summary: str
    evidence_used: List[str] = Field(default_factory=list)
    uncertainty: str = "LOW"
    pharmacological_mechanism: Optional[str] = None
    inconsistencies_detected: List[str] = Field(default_factory=list)
    evidence_gaps_identified: List[str] = Field(default_factory=list)
    requires_professional_review: bool = True


class GeminiTelemetryResponse(BaseModel):
    """Observable operational telemetry for the Gemini reasoning layer."""
    status: str  # LIVE | RATE_LIMITED | QUOTA_EXCEEDED | AUTH_FAILURE | TIMEOUT | API_UNAVAILABLE | DISABLED
    model_used: str
    latency_ms: float = 0.0
    timestamp: str
    error_category: Optional[str] = None
    http_status: Optional[int] = None
    raw_error_message: Optional[str] = None


class GeminiRegimenAssessmentResponse(BaseModel):
    """Regimen-level multi-agent safety consensus from Google Gemini."""
    telemetry: GeminiTelemetryResponse
    overall_consensus: Optional[str] = None
    regimen_agreement: Optional[bool] = None
    assessment_source: str = "GEMINI"  # GEMINI | PHASE4_FALLBACK
    pair_assessments: Dict[str, GeminiPairAssessmentResponse] = Field(default_factory=dict)
    regimen_summary: str = ""
    limitations: List[str] = Field(default_factory=list)
    disclaimer: str = (
        "Gemini AI reasoning serves as an assistive explainability and consensus layer. "
        "It does NOT replace the authoritative Phase 4 clinical decision engine or DailyMed census. "
        "Absence of evidence does NOT establish clinical safety. Clinician review is mandatory."
    )


class PairFindingResponse(BaseModel):
    """Pairwise medication safety decision finding preserving Phase 4 results."""
    pair_id: str
    drug_a_raw: str
    drug_b_raw: str
    drug_a_canonical: str
    drug_b_canonical: str
    decision: str  # CRITICAL | ADVISORY | REVIEW | NO_DOCUMENTED_INTERACTION
    confidence: str  # HIGH_CONFIDENCE | MODERATE_CONFIDENCE | LOW_CONFIDENCE_REVIEW
    evidence_status: str
    model_probability: Optional[float] = None
    requires_professional_review: bool = True
    explanation_summary: str = ""
    clinical_evidence: List[str] = Field(default_factory=list)
    why_flagged: List[str] = Field(default_factory=list)
    uncertainty_notes: List[str] = Field(default_factory=list)
    live_evidence: Optional[LivePairEvidenceResponse] = None
    gemini: Optional[GeminiPairAssessmentResponse] = None


class DuplicateFindingResponse(BaseModel):
    """Duplicate or same-class therapy finding."""
    duplicate_type: str
    drug_a: str
    drug_b: str
    atc_code: Optional[str] = None
    clinical_description: str = ""
    review_recommendation: str = ""


class AuditRecordResponse(BaseModel):
    """Structured audit log record."""
    audit_id: str
    timestamp_utc: str
    engine_version: str
    input_medications: List[str]
    normalized_medications: List[str]
    pair_count: int
    critical_count: int
    advisory_count: int
    review_count: int
    no_documented_interaction_count: int
    duplicate_count: int
    overall_status: str
    requires_professional_review: bool = True


class ProcessingMetadata(BaseModel):
    """Performance telemetry and pipeline execution statistics."""
    request_id: str
    input_type: str
    pipeline_processing_time_ms: float
    phase4_processing_time_ms: Optional[float] = None
    total_time_ms: float
    pages_processed: int = 1


class AnalyzeResponse(BaseModel):
    """
    Unified stable response contract for /analyze endpoint.
    Preserves existing Phase 4 safety result without inventing a second clinical model.
    """
    request_id: str
    status: str  # READY_FOR_SAFETY_ANALYSIS | REVIEW_REQUIRED | EMPTY
    phase4_called: bool
    overall_status: Optional[str] = None  # CRITICAL | ADVISORY | REVIEW | NO_DOCUMENTED_INTERACTION | REVIEW_REQUIRED
    reason: Optional[str] = None
    medications_input: List[str] = Field(default_factory=list)
    canonical_medications: List[str] = Field(default_factory=list)
    resolved_medications: List[ResolvedMedicationResponse] = Field(default_factory=list)
    review_items: List[ReviewItem] = Field(default_factory=list)
    detected_issues: List[str] = Field(default_factory=list)
    pair_findings: List[PairFindingResponse] = Field(default_factory=list)
    duplicate_findings: List[DuplicateFindingResponse] = Field(default_factory=list)
    audit_record: Optional[AuditRecordResponse] = None
    audit_identifier: Optional[str] = None
    live_evidence: Optional[LiveEvidenceRegimenResponse] = None
    gemini_regimen: Optional[GeminiRegimenAssessmentResponse] = None
    disclaimer: str = (
        "MediSafe AI is an assistive medication-safety decision-support tool. "
        "It does not provide medical diagnoses, treatment plans, or autonomous prescribing advice. "
        "Absence of a documented interaction does not indicate that co-administration is clinically safe. "
        "Clinical responsibility rests solely with the attending healthcare professional."
    )
    processing_metadata: ProcessingMetadata


class ErrorResponse(BaseModel):
    """Structured, secure error response without sensitive stack trace leaks."""
    request_id: str
    error_type: str
    message: str
    details: Optional[Any] = None
