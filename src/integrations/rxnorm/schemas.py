"""
MediSafe AI — RxNorm Data Contracts & Schemas
Module: src/integrations/rxnorm/schemas.py
"""

from typing import List, Optional, Any
from pydantic import BaseModel, Field
from enum import Enum


class RxNormResolutionStatus(str, Enum):
    """Resolution status for NLM RxNorm concept retrieval."""
    RESOLVED = "RESOLVED"
    AMBIGUOUS = "AMBIGUOUS"
    UNRESOLVED = "UNRESOLVED"
    API_UNAVAILABLE = "API_UNAVAILABLE"
    RATE_LIMITED = "RATE_LIMITED"
    ERROR = "ERROR"


class RxNormCandidate(BaseModel):
    """Individual concept match candidate returned by RxNorm search."""
    rxcui: str
    name: str
    score: Optional[float] = None
    tty: Optional[str] = None  # IN (Ingredient), PIN (Precise Ingredient), SCD (Clinical Drug), SBD (Branded Drug)
    rank: Optional[str] = None


class RxNormMedication(BaseModel):
    """
    Standardized entity representing NLM RxNorm identity enrichment.
    SAFETY INVARIANT:
    - Distinguishes ingredient, branded drug, and clinical drug formulations.
    - Captures provenance (retrieval timestamp, API status, staleness).
    """
    input_name: str
    rxcui: Optional[str] = None
    normalized_name: Optional[str] = None
    ingredient_names: List[str] = Field(default_factory=list)
    tty: Optional[str] = None
    source: str = "NLM_RXNORM"
    retrieved_at: str
    resolution_status: RxNormResolutionStatus = RxNormResolutionStatus.UNRESOLVED
    confidence: float = 0.0
    candidates: List[RxNormCandidate] = Field(default_factory=list)
    stale: bool = False
    live_refresh_failed: bool = False
    disclaimer: str = (
        "RxNorm concept mappings are provided for standardized terminological reference "
        "and do not constitute autonomous clinical prescribing decisions."
    )
