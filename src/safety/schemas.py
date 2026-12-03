"""
MediSafe AI — Safety Decision Engine Schemas
Module: src/safety/schemas.py

Defines formal, type-safe data contracts for:
- Normalized drug entities
- Evidence lookup findings
- ML predictions & metadata
- Uncertainty assessments
- Duplicate therapy findings
- Pairwise safety decisions & explanations
- Auditable transaction logs
- Overall analysis request and response contracts
"""

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any
from enum import Enum
from datetime import datetime
import uuid


class EvidenceStatus(str, Enum):
    KNOWN_DOCUMENTED_INTERACTION = "KNOWN_DOCUMENTED_INTERACTION"
    NO_DOCUMENTED_INTERACTION_FOUND = "NO_DOCUMENTED_INTERACTION_FOUND"
    INSUFFICIENT_EVIDENCE_UNRESOLVED = "INSUFFICIENT_EVIDENCE_UNRESOLVED"


class DecisionStatus(str, Enum):
    CRITICAL = "CRITICAL"
    ADVISORY = "ADVISORY"
    REVIEW = "REVIEW"
    NO_DOCUMENTED_INTERACTION = "NO_DOCUMENTED_INTERACTION"


class ConfidenceLevel(str, Enum):
    HIGH_CONFIDENCE = "HIGH_CONFIDENCE"
    MODERATE_CONFIDENCE = "MODERATE_CONFIDENCE"
    LOW_CONFIDENCE_REVIEW = "LOW_CONFIDENCE_REVIEW"


class DuplicateType(str, Enum):
    EXACT_DUPLICATE = "EXACT_DUPLICATE"
    SAME_ACTIVE_INGREDIENT = "SAME_ACTIVE_INGREDIENT"
    SAME_THERAPEUTIC_CLASS = "SAME_THERAPEUTIC_CLASS"


@dataclass
class NormalizedDrug:
    """Normalized drug entity representation."""
    raw_name: str
    canonical_name: str
    display_name: str
    pubchem_cid: Optional[str] = None
    atc_codes: List[str] = field(default_factory=list)
    is_pharma_drug: bool = True
    is_ontology_mapped: bool = False
    train_degree: int = 0
    mapping_status: str = "unmapped"


@dataclass
class EvidenceFinding:
    """Evidence finding from authoritative FDA DailyMed interaction corpus."""
    pair_id: str
    drug_a_canonical: str
    drug_b_canonical: str
    evidence_status: EvidenceStatus
    known_interaction: int = 0
    outcome_count: int = 0
    interaction_outcomes: List[str] = field(default_factory=list)
    source_dataset: str = "FDA DailyMed Structured Product Labels (Phase 1/2.2 authoritative census)"


@dataclass
class MLPrediction:
    """ML interaction prediction from Phase 3 Champion HistGradientBoosting model."""
    pair_id: str
    model_probability: float
    predicted_label: int
    operating_threshold: float = 0.20
    tier_1_threshold: float = 0.50
    model_version: str = "phase3_hist_gradient_boosting_full_1to2_v1"
    feature_schema_version: str = "23_features_v1"
    features_vector: Dict[str, float] = field(default_factory=dict)


@dataclass
class UncertaintyAssessment:
    """Deterministic uncertainty and confidence classification."""
    confidence_level: ConfidenceLevel
    train_degree_sum: int
    max_atc_prefix_depth: int
    is_cold_start_entity: bool
    atc_missing_flag: bool
    uncertainty_reasons: List[str] = field(default_factory=list)
    mitigation_guidance: str = ""


@dataclass
class DuplicateFinding:
    """Medication duplication finding."""
    duplicate_type: DuplicateType
    drug_a: str
    drug_b: str
    atc_code: Optional[str] = None
    clinical_description: str = ""
    review_recommendation: str = ""


@dataclass
class SafetyExplanation:
    """Evidence-backed safety explanation."""
    summary: str
    why_flagged: List[str] = field(default_factory=list)
    clinical_evidence: List[str] = field(default_factory=list)
    model_signal_interpretation: str = ""
    uncertainty_notes: List[str] = field(default_factory=list)
    disclaimer: str = (
        "MediSafe AI is a clinical decision-support copilot, not an autonomous prescribing system. "
        "A status of NO_DOCUMENTED_INTERACTION does not guarantee clinical safety. "
        "All medication decisions mandate review by a licensed healthcare professional."
    )


@dataclass
class SafetyFinding:
    """Pairwise medication safety decision finding."""
    pair_id: str
    drug_a_raw: str
    drug_b_raw: str
    drug_a_canonical: str
    drug_b_canonical: str
    decision: DecisionStatus
    confidence: ConfidenceLevel
    evidence_status: EvidenceStatus
    model_probability: Optional[float] = None
    requires_professional_review: bool = True
    explanation: SafetyExplanation = field(default_factory=lambda: SafetyExplanation(summary=""))
    evidence_finding: Optional[EvidenceFinding] = None
    ml_prediction: Optional[MLPrediction] = None
    uncertainty: Optional[UncertaintyAssessment] = None


@dataclass
class AuditRecord:
    """Audit log schema compatible with relational databases (e.g., PostgreSQL)."""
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
    overall_status: DecisionStatus
    requires_professional_review: bool = True


@dataclass
class SafetyAnalysisRequest:
    """Request contract for medication safety analysis."""
    medications: List[str]
    patient_context: Optional[Dict[str, Any]] = None


@dataclass
class SafetyAnalysisResponse:
    """Response contract returned by the Safety Engine."""
    analysis_id: str
    engine_version: str
    timestamp_utc: str
    overall_status: DecisionStatus
    medications_input: List[str]
    medications_normalized: List[Dict[str, Any]]
    findings: List[SafetyFinding]
    duplicates: List[DuplicateFinding]
    audit_record: AuditRecord
    requires_professional_review: bool = True
    regulatory_disclaimer: str = (
        "MediSafe AI is an assistive medication-safety decision-support tool. "
        "It does not provide medical diagnoses, treatment plans, or autonomous prescribing advice. "
        "Absence of a documented interaction does not indicate that co-administration is clinically safe. "
        "Clinical responsibility rests solely with the attending healthcare professional."
    )

    def to_dict(self) -> Dict[str, Any]:
        """Convert response to dictionary for JSON serialization."""
        return asdict(self)
