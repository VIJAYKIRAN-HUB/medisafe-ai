"""
MediSafe AI — Analysis Repository
Module: src/db/repositories/analysis_repo.py
"""

import json
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select

from src.db.models import (
    Analysis,
    Medication,
    Finding,
    ReviewItem,
    AnalysisFile,
    ReviewStatus
)


class AnalysisRepository:
    def __init__(self, session: Session):
        self.session = session

    def create(
        self,
        analysis_id: str,
        input_type: str,
        status: str,
        phase4_called: bool,
        phase4_eligible: bool,
        user_id: Optional[str] = None,
        overall_status: Optional[str] = None,
        reason: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        pipeline_processing_time_ms: float = 0.0,
        phase4_processing_time_ms: float = 0.0,
        total_time_ms: float = 0.0,
        pages_processed: int = 1,
        medications: Optional[List[Dict[str, Any]]] = None,
        findings: Optional[List[Dict[str, Any]]] = None,
        review_items: Optional[List[Dict[str, Any]]] = None,
        file_metadata: Optional[Dict[str, Any]] = None
    ) -> Analysis:
        """Atomically create analysis and all associated relational records."""
        analysis = Analysis(
            id=analysis_id,
            user_id=user_id,
            input_type=input_type,
            status=status,
            overall_status=overall_status,
            phase4_called=phase4_called,
            phase4_eligible=phase4_eligible,
            reason=reason,
            idempotency_key=idempotency_key,
            pipeline_processing_time_ms=pipeline_processing_time_ms,
            phase4_processing_time_ms=phase4_processing_time_ms,
            total_time_ms=total_time_ms,
            pages_processed=pages_processed,
            completed_at=datetime.now(timezone.utc)
        )
        self.session.add(analysis)

        # 1. Medications
        if medications:
            for m in medications:
                atc_json = json.dumps(m.get("atc_codes", [])) if m.get("atc_codes") else None
                reasons_json = json.dumps(m.get("review_reasons", [])) if m.get("review_reasons") else None
                
                # Format primary strength and frequency if lists
                strengths = m.get("strengths") or []
                primary_strength = strengths[0] if isinstance(strengths, list) and strengths else m.get("strength")
                
                freqs = m.get("frequencies") or []
                primary_freq = freqs[0] if isinstance(freqs, list) and freqs else m.get("frequency")

                med = Medication(
                    analysis_id=analysis_id,
                    raw_text=m.get("raw_text", m.get("canonical_name", "")),
                    canonical_name=m.get("canonical_name"),
                    display_name=m.get("display_name"),
                    pubchem_cid=m.get("pubchem_cid"),
                    atc_codes_json=atc_json,
                    occurrence_count=m.get("occurrence_count", 1),
                    strength=primary_strength,
                    frequency=primary_freq,
                    resolution_status=m.get("resolution_status", "RESOLVED"),
                    resolution_confidence=m.get("resolution_confidence", 1.0),
                    ocr_confidence=m.get("ocr_confidence"),
                    source_type=m.get("source_type"),
                    source_page=m.get("source_page", 1),
                    has_conflict=m.get("has_conflict", False),
                    requires_review=m.get("requires_review", False),
                    review_reasons_json=reasons_json
                )
                self.session.add(med)

        # 2. Pair Findings (Preserving Phase 4 decisions immutably)
        if findings:
            for f in findings:
                evidence_json = json.dumps(f.get("clinical_evidence", [])) if f.get("clinical_evidence") else None
                why_json = json.dumps(f.get("why_flagged", [])) if f.get("why_flagged") else None
                uncertainty_json = json.dumps(f.get("uncertainty_notes", [])) if f.get("uncertainty_notes") else None

                finding = Finding(
                    analysis_id=analysis_id,
                    pair_id=f.get("pair_id", ""),
                    drug_a_raw=f.get("drug_a_raw", ""),
                    drug_b_raw=f.get("drug_b_raw", ""),
                    drug_a_canonical=f.get("drug_a_canonical", ""),
                    drug_b_canonical=f.get("drug_b_canonical", ""),
                    decision=f.get("decision", "REVIEW"),
                    confidence=f.get("confidence", "MODERATE_CONFIDENCE"),
                    evidence_status=f.get("evidence_status", "KNOWN_DOCUMENTED_INTERACTION"),
                    model_probability=f.get("model_probability"),
                    requires_professional_review=f.get("requires_professional_review", True),
                    explanation_summary=f.get("explanation_summary", ""),
                    clinical_evidence_json=evidence_json,
                    why_flagged_json=why_json,
                    uncertainty_notes_json=uncertainty_json
                )
                self.session.add(finding)

        # 3. Review Items
        if review_items:
            for r in review_items:
                cands_json = json.dumps(r.get("candidates", [])) if r.get("candidates") else None
                rev = ReviewItem(
                    analysis_id=analysis_id,
                    candidate_id=r.get("candidate_id"),
                    raw_text=r.get("raw_text", ""),
                    status=r.get("status", "UNRESOLVED"),
                    reason=r.get("reason", "Review required"),
                    candidates_json=cands_json,
                    source_page=r.get("source_page", 1),
                    review_status=ReviewStatus.PENDING_REVIEW
                )
                self.session.add(rev)

        # 4. File Metadata
        if file_metadata:
            f_rec = AnalysisFile(
                analysis_id=analysis_id,
                original_filename=file_metadata["original_filename"],
                content_type=file_metadata["content_type"],
                size_bytes=file_metadata["size_bytes"],
                sha256_hash=file_metadata["sha256_hash"],
                storage_reference=file_metadata["storage_reference"]
            )
            self.session.add(f_rec)

        self.session.flush()
        return analysis

    def get_by_id(self, analysis_id: str, user_id: Optional[str] = None) -> Optional[Analysis]:
        """
        Retrieve analysis with full relational children.
        Enforces authorization boundary: if user_id is provided, must match analysis.user_id.
        """
        stmt = (
            select(Analysis)
            .where(Analysis.id == analysis_id)
            .options(
                selectinload(Analysis.medications),
                selectinload(Analysis.findings),
                selectinload(Analysis.review_items).selectinload(ReviewItem.actions),
                selectinload(Analysis.files)
            )
        )
        if user_id is not None:
            stmt = stmt.where(Analysis.user_id == user_id)
            
        return self.session.execute(stmt).scalar_one_or_none()

    def get_by_idempotency_key(self, key: str) -> Optional[Analysis]:
        """Check for existing analysis with this idempotency key."""
        if not key:
            return None
        stmt = (
            select(Analysis)
            .where(Analysis.idempotency_key == key)
            .options(
                selectinload(Analysis.medications),
                selectinload(Analysis.findings),
                selectinload(Analysis.review_items),
                selectinload(Analysis.files)
            )
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def list_analyses(
        self,
        user_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[Analysis]:
        """List analyses with pagination and optional user scoping."""
        stmt = (
            select(Analysis)
            .order_by(Analysis.created_at.desc())
            .options(
                selectinload(Analysis.medications),
                selectinload(Analysis.findings),
                selectinload(Analysis.review_items)
            )
            .limit(limit)
            .offset(offset)
        )
        if user_id is not None:
            stmt = stmt.where(Analysis.user_id == user_id)
            
        return list(self.session.execute(stmt).scalars().all())

    def count_analyses(self, user_id: Optional[str] = None) -> int:
        """Count total persisted analyses."""
        from sqlalchemy import func as sqla_func
        stmt = select(sqla_func.count(Analysis.id))
        if user_id is not None:
            stmt = stmt.where(Analysis.user_id == user_id)
        return self.session.execute(stmt).scalar_one() or 0
