"""
MediSafe AI — openFDA Data Contracts & Schemas
Module: src/integrations/openfda/schemas.py
"""

from typing import List, Optional
from pydantic import BaseModel, Field
from enum import Enum


class EvidenceType(str, Enum):
    """Classification of clinical evidence items."""
    DRUG_INTERACTION = "DRUG_INTERACTION"
    CONTRAINDICATION = "CONTRAINDICATION"
    WARNING = "WARNING"
    BOXED_WARNING = "BOXED_WARNING"
    ADVERSE_REACTION = "ADVERSE_REACTION"
    LABEL_INFORMATION = "LABEL_INFORMATION"
    IDENTITY_INFORMATION = "IDENTITY_INFORMATION"


class OpenFDALabelEvidence(BaseModel):
    """
    Concise, bounded excerpt of a clinical label section.
    SAFETY INVARIANT:
    - Never dumps whole 100KB labels; bounds excerpt length.
    - Preserves provenance (source, set_id, retrieved_at, URL).
    """
    source: str = "FDA_OPENFDA"
    source_type: str = "STRUCTURED_PRODUCT_LABEL"
    medication: str
    evidence_type: str
    title: str
    text_summary: str
    source_identifier: Optional[str] = None
    source_url: Optional[str] = None
    retrieved_at: str
    freshness: str = "CURRENT"
    confidence: float = 1.0
    raw_reference: Optional[str] = None


class OpenFDADrugLabel(BaseModel):
    """
    Structured representation of FDA openFDA Drug Label data.
    """
    drug_name: str
    generic_name: Optional[str] = None
    brand_name: Optional[str] = None
    active_ingredients: List[str] = Field(default_factory=list)
    set_id: Optional[str] = None
    spl_id: Optional[str] = None
    boxed_warnings: List[str] = Field(default_factory=list)
    contraindications: List[str] = Field(default_factory=list)
    drug_interactions: List[str] = Field(default_factory=list)
    warnings_and_cautions: List[str] = Field(default_factory=list)
    adverse_reactions: List[str] = Field(default_factory=list)
    status: str = "LIVE_EVIDENCE_NOT_FOUND"  # LIVE_EVIDENCE_FOUND | LIVE_EVIDENCE_NOT_FOUND | API_UNAVAILABLE | RATE_LIMITED | ERROR
    source_url: Optional[str] = None
    retrieved_at: str
    stale: bool = False
    live_refresh_failed: bool = False
    disclaimer: str = (
        "FDA structured product label data is retrieved for clinical decision support. "
        "Lack of documented interaction in a single label does NOT guarantee clinical safety."
    )
