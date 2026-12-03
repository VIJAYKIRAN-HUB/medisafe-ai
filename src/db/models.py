"""
MediSafe AI — Phase 8 Relational Database Models
Module: src/db/models.py

Defines normalized PostgreSQL entities for:
1. Users & RBAC (Admin, Clinician, Reviewer)
2. Analyses & Execution Provenance
3. Canonical Medications & Extraction Provenance
4. Pairwise Findings (Preserving Phase 4 Decisions Immutably)
5. Review Items & Human Review Actions
6. Prescription File Metadata
7. Append-Oriented Clinical Audit Events
"""

import uuid
from enum import Enum
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any

from sqlalchemy import (
    Column,
    String,
    Boolean,
    Float,
    Integer,
    Text,
    DateTime,
    ForeignKey,
    Enum as SQLEnum,
    Index
)
from sqlalchemy.orm import relationship, Mapped, mapped_column
from sqlalchemy.sql import func

from src.db.database import Base


class UserRole(str, Enum):
    """Role-based access control tiers."""
    ADMIN = "ADMIN"
    CLINICIAN = "CLINICIAN"
    REVIEWER = "REVIEWER"


class ReviewStatus(str, Enum):
    """Lifecycle status of items requiring clinician review."""
    PENDING_REVIEW = "PENDING_REVIEW"
    IN_REVIEW = "IN_REVIEW"
    REVIEWED = "REVIEWED"


class ReviewActionType(str, Enum):
    """Human-in-the-loop review decision."""
    CONFIRMED = "CONFIRMED"
    DISMISSED = "DISMISSED"
    NEEDS_MORE_INFORMATION = "NEEDS_MORE_INFORMATION"


class User(Base):
    """Registered clinical user with role-based permissions."""
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(SQLEnum(UserRole), default=UserRole.CLINICIAN, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    analyses: Mapped[List["Analysis"]] = relationship("Analysis", back_populates="user", cascade="all, delete-orphan")
    review_actions: Mapped[List["ReviewAction"]] = relationship("ReviewAction", back_populates="reviewer")
    audit_events: Mapped[List["AuditEvent"]] = relationship("AuditEvent", back_populates="user")


class Analysis(Base):
    """Immutable persistent record of an analysis lifecycle."""
    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    input_type: Mapped[str] = mapped_column(String(32), nullable=False)  # "manual" | "document"
    status: Mapped[str] = mapped_column(String(64), nullable=False)  # "READY_FOR_SAFETY_ANALYSIS", "REVIEW_REQUIRED", "EMPTY"
    overall_status: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)  # "CRITICAL", "ADVISORY", "REVIEW", "NO_DOCUMENTED_INTERACTION"
    phase4_called: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    phase4_eligible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(128), unique=True, index=True, nullable=True)
    
    pipeline_processing_time_ms: Mapped[float] = mapped_column(Float, default=0.0)
    phase4_processing_time_ms: Mapped[float] = mapped_column(Float, default=0.0)
    total_time_ms: Mapped[float] = mapped_column(Float, default=0.0)
    pages_processed: Mapped[int] = mapped_column(Integer, default=1)
    
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    user: Mapped[Optional["User"]] = relationship("User", back_populates="analyses")
    medications: Mapped[List["Medication"]] = relationship("Medication", back_populates="analysis", cascade="all, delete-orphan")
    findings: Mapped[List["Finding"]] = relationship("Finding", back_populates="analysis", cascade="all, delete-orphan")
    review_items: Mapped[List["ReviewItem"]] = relationship("ReviewItem", back_populates="analysis", cascade="all, delete-orphan")
    files: Mapped[List["AnalysisFile"]] = relationship("AnalysisFile", back_populates="analysis", cascade="all, delete-orphan")
    audit_events: Mapped[List["AuditEvent"]] = relationship("AuditEvent", back_populates="analysis")


class Medication(Base):
    """Extracted and resolved medication entity associated with an analysis."""
    __tablename__ = "medications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    analysis_id: Mapped[str] = mapped_column(String(36), ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False, index=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    pubchem_cid: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    atc_codes_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    occurrence_count: Mapped[int] = mapped_column(Integer, default=1)
    strength: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    frequency: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    resolution_status: Mapped[str] = mapped_column(String(32), default="RESOLVED")  # RESOLVED | AMBIGUOUS | UNRESOLVED | INVALID
    resolution_confidence: Mapped[float] = mapped_column(Float, default=1.0)
    ocr_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    source_page: Mapped[int] = mapped_column(Integer, default=1)
    has_conflict: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_review: Mapped[bool] = mapped_column(Boolean, default=False)
    review_reasons_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), nullable=False)

    # Relationships
    analysis: Mapped["Analysis"] = relationship("Analysis", back_populates="medications")


class Finding(Base):
    """
    Pairwise medication interaction finding.
    IMMUTABILITY RULE: Findings store the exact Phase 4 output and cannot be rewritten.
    """
    __tablename__ = "findings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    analysis_id: Mapped[str] = mapped_column(String(36), ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False, index=True)
    pair_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    drug_a_raw: Mapped[str] = mapped_column(String(255), nullable=False)
    drug_b_raw: Mapped[str] = mapped_column(String(255), nullable=False)
    drug_a_canonical: Mapped[str] = mapped_column(String(255), nullable=False)
    drug_b_canonical: Mapped[str] = mapped_column(String(255), nullable=False)
    decision: Mapped[str] = mapped_column(String(64), nullable=False)  # CRITICAL, ADVISORY, REVIEW, NO_DOCUMENTED_INTERACTION
    confidence: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_status: Mapped[str] = mapped_column(String(64), nullable=False)
    model_probability: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    requires_professional_review: Mapped[bool] = mapped_column(Boolean, default=True)
    explanation_summary: Mapped[str] = mapped_column(Text, default="")
    clinical_evidence_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    why_flagged_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    uncertainty_notes_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), nullable=False)

    # Relationships
    analysis: Mapped["Analysis"] = relationship("Analysis", back_populates="findings")


class ReviewItem(Base):
    """Prescription candidate requiring pharmacist or clinician review."""
    __tablename__ = "review_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    analysis_id: Mapped[str] = mapped_column(String(36), ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False, index=True)
    candidate_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # UNRESOLVED | AMBIGUOUS | INVALID | CONFLICT | ERROR
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    candidates_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_page: Mapped[Optional[int]] = mapped_column(Integer, default=1)
    review_status: Mapped[ReviewStatus] = mapped_column(SQLEnum(ReviewStatus), default=ReviewStatus.PENDING_REVIEW, nullable=False, index=True)
    assigned_to_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    analysis: Mapped["Analysis"] = relationship("Analysis", back_populates="review_items")
    actions: Mapped[List["ReviewAction"]] = relationship("ReviewAction", back_populates="review_item", cascade="all, delete-orphan")


class ReviewAction(Base):
    """
    Human-in-the-loop review decision record.
    NON-MUTATION RULE: This records an additive reviewer decision; it never rewrites the AI output.
    """
    __tablename__ = "review_actions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    review_item_id: Mapped[str] = mapped_column(String(36), ForeignKey("review_items.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    action: Mapped[ReviewActionType] = mapped_column(SQLEnum(ReviewActionType), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), nullable=False)

    # Relationships
    review_item: Mapped["ReviewItem"] = relationship("ReviewItem", back_populates="actions")
    reviewer: Mapped["User"] = relationship("User", back_populates="review_actions")


class AnalysisFile(Base):
    """Metadata tracking for uploaded prescription documents stored in controlled storage."""
    __tablename__ = "analysis_files"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    analysis_id: Mapped[str] = mapped_column(String(36), ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False, index=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    storage_reference: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), nullable=False)

    # Relationships
    analysis: Mapped["Analysis"] = relationship("Analysis", back_populates="files")


class AuditEvent(Base):
    """
    Append-only clinical compliance audit event.
    RECORDS MUST NEVER BE OVERWRITTEN OR DELETED.
    """
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    event_id: Mapped[str] = mapped_column(String(36), unique=True, index=True, default=lambda: str(uuid.uuid4()))
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    analysis_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("analyses.id", ondelete="SET NULL"), nullable=True, index=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    timestamp_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), nullable=False, index=True)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    user: Mapped[Optional["User"]] = relationship("User", back_populates="audit_events")
    analysis: Mapped[Optional["Analysis"]] = relationship("Analysis", back_populates="audit_events")


class ExternalDrugIdentityCache(Base):
    """
    Persistent cache for external drug identity resolution (e.g., NLM RxNorm).
    Stores canonical concepts, RxCUIs, and active ingredients without storing patient data.
    """
    __tablename__ = "external_drug_identity_cache"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    provider: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # "RXNORM"
    lookup_key: Mapped[str] = mapped_column(String(255), nullable=False, index=True)  # sanitized search string
    normalized_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    external_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)  # e.g., RxCUI
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # RESOLVED | AMBIGUOUS | UNRESOLVED | ERROR
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_drug_identity_provider_key", "provider", "lookup_key"),
    )


class ExternalEvidenceCache(Base):
    """
    Persistent cache for external labeling and interaction evidence (e.g., FDA openFDA).
    Stores structured warning excerpts, contraindications, and interaction summaries with provenance.
    """
    __tablename__ = "external_evidence_cache"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    provider: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # "OPENFDA"
    lookup_key: Mapped[str] = mapped_column(String(255), nullable=False, index=True)  # drug or pair key
    evidence_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # LABEL_WARNINGS | DRUG_INTERACTION | etc.
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # LIVE_EVIDENCE_FOUND | LIVE_EVIDENCE_NOT_FOUND | ERROR
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_evidence_provider_key_type", "provider", "lookup_key", "evidence_type"),
    )

