"""
MediSafe AI — Persistent Analysis History Routes
Module: src/api/routes/history.py
"""

from typing import List, Optional, Dict, Any
import json
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from src.db.database import get_db
from src.db.models import User, UserRole, Analysis
from src.db.repositories.analysis_repo import AnalysisRepository
from src.api.auth import get_current_user
from src.api.schemas import (
    AnalyzeResponse,
    ResolvedMedicationResponse,
    MedicationOccurrenceResponse,
    PairFindingResponse,
    ReviewItem,
    ProcessingMetadata
)

router = APIRouter(prefix="/analyses", tags=["History & Analyses"])


class AnalysisSummaryItem(BaseModel):
    id: str
    created_at: str
    input_type: str
    status: str
    overall_status: Optional[str] = None
    phase4_called: bool
    medication_count: int
    findings_count: int
    review_items_count: int
    total_time_ms: float


class AnalysisListResponse(BaseModel):
    total: int
    items: List[AnalysisSummaryItem]


@router.get("", response_model=AnalysisListResponse)
def list_analyses(
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    List historical medication analyses.
    Clinicians see only their own analyses; Reviewers & Admins can access system-wide history.
    """
    repo = AnalysisRepository(db)
    
    # Enforce RBAC boundary
    user_scope = current_user.id if current_user.role == UserRole.CLINICIAN else None
    
    analyses = repo.list_analyses(user_id=user_scope, limit=limit, offset=offset)
    total_count = repo.count_analyses(user_id=user_scope)

    items = [
        AnalysisSummaryItem(
            id=a.id,
            created_at=a.created_at.isoformat(),
            input_type=a.input_type,
            status=a.status,
            overall_status=a.overall_status,
            phase4_called=a.phase4_called,
            medication_count=len(a.medications),
            findings_count=len(a.findings),
            review_items_count=len(a.review_items),
            total_time_ms=a.total_time_ms
        )
        for a in analyses
    ]

    return AnalysisListResponse(total=total_count, items=items)


@router.get("/{analysis_id}", response_model=AnalyzeResponse)
def get_analysis_detail(
    analysis_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Retrieve full persistent analysis details by analysis ID.
    Strictly verifies authorization: non-admin clinicians cannot inspect another clinician's analysis.
    """
    repo = AnalysisRepository(db)
    analysis = repo.get_by_id(analysis_id)
    if not analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis '{analysis_id}' not found."
        )

    # Authorization Check
    if current_user.role == UserRole.CLINICIAN and analysis.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. You do not have permission to view this analysis."
        )

    # Map relational records back to AnalyzeResponse
    canonical_meds = [m.canonical_name for m in analysis.medications if m.canonical_name]
    
    resolved_meds = []
    for m in analysis.medications:
        atcs = json.loads(m.atc_codes_json) if m.atc_codes_json else []
        reasons = json.loads(m.review_reasons_json) if m.review_reasons_json else []
        resolved_meds.append(ResolvedMedicationResponse(
            canonical_name=m.canonical_name or m.raw_text,
            display_name=m.display_name,
            pubchem_cid=m.pubchem_cid,
            atc_codes=atcs,
            occurrence_count=m.occurrence_count,
            strengths=[m.strength] if m.strength else [],
            frequencies=[m.frequency] if m.frequency else [],
            has_conflict=m.has_conflict,
            requires_review=m.requires_review,
            review_reasons=reasons,
            occurrences=[
                MedicationOccurrenceResponse(
                    raw_text=m.raw_text,
                    candidate_drug=m.canonical_name,
                    strength=m.strength,
                    frequency=m.frequency,
                    source_page=m.source_page,
                    ocr_confidence=m.ocr_confidence,
                    resolution_confidence=m.resolution_confidence
                )
            ]
        ))

    pair_findings = []
    for f in analysis.findings:
        evidence = json.loads(f.clinical_evidence_json) if f.clinical_evidence_json else []
        why = json.loads(f.why_flagged_json) if f.why_flagged_json else []
        notes = json.loads(f.uncertainty_notes_json) if f.uncertainty_notes_json else []
        pair_findings.append(PairFindingResponse(
            pair_id=f.pair_id,
            drug_a_raw=f.drug_a_raw,
            drug_b_raw=f.drug_b_raw,
            drug_a_canonical=f.drug_a_canonical,
            drug_b_canonical=f.drug_b_canonical,
            decision=f.decision,
            confidence=f.confidence,
            evidence_status=f.evidence_status,
            model_probability=f.model_probability,
            requires_professional_review=f.requires_professional_review,
            explanation_summary=f.explanation_summary,
            clinical_evidence=evidence,
            why_flagged=why,
            uncertainty_notes=notes
        ))

    review_items = []
    for r in analysis.review_items:
        cands = json.loads(r.candidates_json) if r.candidates_json else []
        review_items.append(ReviewItem(
            candidate_id=r.candidate_id,
            raw_text=r.raw_text,
            status=r.status,
            reason=r.reason,
            candidates=cands,
            source_page=r.source_page
        ))

    return AnalyzeResponse(
        request_id=analysis.id,
        status=analysis.status,
        phase4_called=analysis.phase4_called,
        overall_status=analysis.overall_status,
        reason=analysis.reason,
        medications_input=[m.raw_text for m in analysis.medications],
        canonical_medications=canonical_meds,
        resolved_medications=resolved_meds,
        review_items=review_items,
        detected_issues=[analysis.reason] if analysis.reason else [],
        pair_findings=pair_findings,
        duplicate_findings=[],
        audit_record=None,
        audit_identifier=analysis.id,
        processing_metadata=ProcessingMetadata(
            request_id=analysis.id,
            input_type=analysis.input_type,
            pipeline_processing_time_ms=analysis.pipeline_processing_time_ms,
            phase4_processing_time_ms=analysis.phase4_processing_time_ms,
            total_time_ms=analysis.total_time_ms,
            pages_processed=analysis.pages_processed
        )
    )
