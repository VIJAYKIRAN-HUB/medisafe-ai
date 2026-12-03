"""
MediSafe AI — Live Evidence Data Contracts
Module: src/safety/live_evidence/models.py

Defines formal models for multi-source evidence synthesis:
1. Local authoritative DDI census (17,042 DailyMed pairs).
2. NLM RxNorm identity concepts & active ingredients.
3. FDA openFDA structured labeling (Boxed Warnings, Contraindications, DDIs).
4. Phase 3/4 HistGradientBoosting ML risk signal.
"""

from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

from src.integrations.rxnorm.schemas import RxNormMedication
from src.integrations.openfda.schemas import OpenFDADrugLabel


class LivePairEvidenceStatus(str, Enum):
    """Pair-level evidence status distinguishing direct pair interactions from generic warnings."""
    DIRECT_PAIR_INTERACTION_FOUND = "DIRECT_PAIR_INTERACTION_FOUND"
    LOCAL_AUTHORITATIVE_INTERACTION_FOUND = "LOCAL_AUTHORITATIVE_INTERACTION_FOUND"
    DRUG_A_INTERACTIONS_MENTIONED = "DRUG_A_INTERACTIONS_MENTIONED"
    DRUG_B_INTERACTIONS_MENTIONED = "DRUG_B_INTERACTIONS_MENTIONED"
    BOTH_LABELS_RETRIEVED_NO_DIRECT_EVIDENCE = "BOTH_LABELS_RETRIEVED_NO_DIRECT_EVIDENCE"
    LABELS_UNAVAILABLE = "LABELS_UNAVAILABLE"
    NO_DOCUMENTED_INTERACTION_FOUND = "NO_DOCUMENTED_INTERACTION_FOUND"


class LiveEvidenceItem(BaseModel):
    """
    Standardized, bounded evidence excerpt with complete source provenance.
    """
    source: str  # "FDA_OPENFDA" | "NLM_RXNORM" | "LOCAL_DAILYMED" | "ML_SIGNAL"
    source_type: str  # "STRUCTURED_PRODUCT_LABEL" | "AUTHORITATIVE_DDI_CENSUS" | etc.
    medication: str
    evidence_type: str  # "DRUG_INTERACTION" | "BOXED_WARNING" | "CONTRAINDICATION" | etc.
    title: str
    summary: str
    source_identifier: Optional[str] = None  # SPL set_id, RxCUI, Pair ID
    source_url: Optional[str] = None
    retrieved_at: str
    stale: bool = False
    confidence: float = 1.0


class MLSignalDetail(BaseModel):
    """
    Context for machine learning inference signal.
    SAFETY INVARIANT:
    - Never presented as absolute clinical truth.
    - Exposes probability, uncertainty, cold start status, and training population context.
    """
    model_available: bool = False
    model_probability: Optional[float] = None
    uncertainty_level: str = "LOW"
    cold_start: bool = False
    training_population_note: str = (
        "Phase 3 HistGradientBoosting classifier trained on 17,042 positive DailyMed DDI pairs "
        "and 23 graph/biochemical features. Serves as a supporting risk signal, NOT clinical truth."
    )


class LivePairEvidence(BaseModel):
    """
    Multi-source evidence profile for an individual medication pair.
    """
    pair_id: str
    drug_a: str
    drug_b: str
    pair_evidence_status: LivePairEvidenceStatus
    direct_evidence_found: bool = False
    local_ddi_present: bool = False
    local_ddi_outcomes: List[str] = Field(default_factory=list)
    fda_evidence_items: List[LiveEvidenceItem] = Field(default_factory=list)
    ml_signal: Optional[MLSignalDetail] = None
    reconciliation_summary: str = ""
    limitations: List[str] = Field(default_factory=list)


class LiveRegimenEvidence(BaseModel):
    """
    Regimen-level live evidence synthesis.
    """
    identities: Dict[str, RxNormMedication] = Field(default_factory=dict)
    labels: Dict[str, OpenFDADrugLabel] = Field(default_factory=dict)
    pairs: Dict[str, LivePairEvidence] = Field(default_factory=dict)
    availability: Dict[str, str] = Field(default_factory=dict)  # {"rxnorm": "available", "openfda": "available"}
    regimen_limitations: List[str] = Field(default_factory=list)
    disclaimer: str = (
        "Live external evidence from NLM RxNorm and FDA openFDA is provided to assist clinical evaluation. "
        "Lack of a documented interaction in consulted sources does NOT establish clinical safety. "
        "All co-administration decisions mandate professional review by a licensed healthcare provider."
    )
