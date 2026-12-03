"""
MediSafe AI — Medication Analysis Router
Module: src/api/routes/analyze.py

Exposes endpoints for medication safety analysis across:
1. Manual medication lists (JSON)
2. Prescription document files (multipart/form-data: PNG, JPG, JPEG, WEBP, BMP, TIFF, PDF)

PHASE 8 ENHANCEMENTS:
- Transactional persistence to PostgreSQL (Analyses, Medications, Findings, Review Items).
- Controlled file storage with SHA-256 integrity and path traversal protection.
- Support for Idempotency-Key headers to prevent duplicate executions.
- Optional/enforced authentication association (`user_id`).
- Append-oriented audit logging (`ANALYSIS_CREATED`, `ANALYSIS_COMPLETED`, `FILE_UPLOADED`).

SAFETY CRITICAL INVARIANTS:
1. The API layer is an orchestration and interface boundary only.
2. MUST NOT reimplement OCR, candidate extraction, normalization, or aggregation.
3. NEVER bypasses to_phase4_input().
4. ONLY prescriptions with processing_complete == True and phase4_eligible == True may call Phase 4.
5. If blocked, returns structured HTTP 200 with phase4_called=False and review items.
   Never raises HTTP 500 for normal clinical review outcomes.
6. Temporary files are safely created with UUID names, bounded at 15MB, and cleaned up in finally blocks.
7. Magic bytes and file integrity are validated before processing.
"""

import os
import time
import uuid
import json
import logging
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Any, Union

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from src.api.schemas import (
    AnalyzeManualRequest,
    AnalyzeResponse,
    ReviewItem,
    MedicationOccurrenceResponse,
    ResolvedMedicationResponse,
    PairFindingResponse,
    DuplicateFindingResponse,
    AuditRecordResponse,
    ProcessingMetadata,
    LiveIdentityResponse,
    LiveEvidenceItemResponse,
    LivePairEvidenceResponse,
    LiveEvidenceRegimenResponse,
    GeminiPairAssessmentResponse,
    GeminiTelemetryResponse,
    GeminiRegimenAssessmentResponse
)
from src.api.dependencies import (
    get_ingestion_pipeline,
    get_safety_engine,
    get_live_evidence_service,
    get_gemini_service,
    get_max_file_size,
    get_supported_extensions
)
from src.ocr.ingestion import DocumentIngestionPipeline
from src.ocr.aggregator import PrescriptionMedicationList, PrescriptionStatus
from src.ocr.schemas import ResolutionStatus
from src.safety.safety_engine import SafetyEngine
from src.safety.schemas import SafetyAnalysisResponse

from src.db.database import get_db
from src.db.models import User, Analysis
from src.db.repositories.analysis_repo import AnalysisRepository
from src.db.repositories.audit_repo import AuditRepository
from src.storage.file_storage import FileStorageService
from src.api.auth import get_optional_current_user

logger = logging.getLogger("medisafe.analyze")
router = APIRouter(tags=["Analysis"])

# Magic byte signatures for supported file types
MAGIC_SIGNATURES = {
    ".pdf": [b"%PDF-"],
    ".png": [b"\x89PNG\r\n\x1a\n"],
    ".jpg": [b"\xff\xd8\xff"],
    ".jpeg": [b"\xff\xd8\xff"],
    ".webp": [b"RIFF"],  # also checks bytes 8:12 == b"WEBP"
    ".bmp": [b"BM"],
    ".tiff": [b"II*\x00", b"MM\x00*"],
    ".tif": [b"II*\x00", b"MM\x00*"]
}


def _validate_magic_bytes(ext: str, header: bytes) -> bool:
    """Validate that the file header matches known signatures for the declared extension."""
    ext = ext.lower()
    if ext not in MAGIC_SIGNATURES:
        return False

    signatures = MAGIC_SIGNATURES[ext]
    for sig in signatures:
        if header.startswith(sig):
            if ext == ".webp":
                if len(header) >= 12 and header[8:12] == b"WEBP":
                    return True
                return False
            return True
    return False


def _build_review_items(plist: PrescriptionMedicationList) -> List[ReviewItem]:
    """Extract structured review items for all non-resolved candidates and conflicts."""
    items: List[ReviewItem] = []

    # 1. Unresolved medications
    for cand in plist.unresolved_medications:
        items.append(ReviewItem(
            candidate_id=cand.candidate_id,
            raw_text=cand.raw_text,
            status="UNRESOLVED",
            reason="Medication name could not be resolved to an authoritative catalog entry",
            candidates=[],
            source_page=cand.source_page
        ))

    # 2. Ambiguous medications
    for cand in plist.ambiguous_medications:
        cand_matches = list(cand.possible_matches)
        items.append(ReviewItem(
            candidate_id=cand.candidate_id,
            raw_text=cand.raw_text,
            status="AMBIGUOUS",
            reason="Medication text matched multiple catalog entities with close confidence margin",
            candidates=cand_matches,
            source_page=cand.source_page
        ))

    # 3. Invalid candidates
    for cand in plist.invalid_medications:
        items.append(ReviewItem(
            candidate_id=cand.candidate_id,
            raw_text=cand.raw_text,
            status="INVALID",
            reason="Candidate string contained invalid or unparseable medication syntax",
            candidates=[],
            source_page=cand.source_page
        ))

    # 4. Resolved medications with conflicting strengths or frequencies
    for med in plist.resolved_medications:
        if med.has_strength_conflict or med.has_frequency_conflict:
            reasons = "; ".join(med.review_reasons) if med.review_reasons else "Conflicting regimen parameters"
            items.append(ReviewItem(
                candidate_id=None,
                raw_text=med.canonical_name,
                status="CONFLICT",
                reason=reasons,
                candidates=[],
                source_page=1
            ))

    # 5. Ingestion pipeline errors (e.g. unreadable pages)
    for err in plist.errors:
        items.append(ReviewItem(
            candidate_id=None,
            raw_text="Document Ingestion",
            status="ERROR",
            reason=err,
            candidates=[],
            source_page=None
        ))

    return items


def _build_resolved_medications(plist: PrescriptionMedicationList) -> List[ResolvedMedicationResponse]:
    """Convert resolved medications to API response models."""
    res = []
    for med in plist.resolved_medications:
        occs = [
            MedicationOccurrenceResponse(
                raw_text=occ.raw_text,
                candidate_drug=occ.candidate_drug,
                strength=occ.strength,
                frequency=occ.frequency,
                source_page=occ.source_page,
                ocr_confidence=occ.ocr_confidence,
                resolution_confidence=occ.resolution_confidence
            )
            for occ in med.occurrences
        ]
        res.append(ResolvedMedicationResponse(
            canonical_name=med.canonical_name,
            display_name=med.display_name,
            pubchem_cid=med.pubchem_cid,
            atc_codes=med.atc_codes,
            occurrence_count=med.occurrence_count,
            strengths=med.strengths,
            frequencies=med.frequencies,
            has_conflict=(med.has_strength_conflict or med.has_frequency_conflict),
            requires_review=med.requires_review,
            review_reasons=med.review_reasons,
            occurrences=occs
        ))
    return res


def _cached_analysis_to_response(existing: Analysis) -> AnalyzeResponse:
    """Format an existing persisted Analysis entity as an AnalyzeResponse."""
    canonical_meds = [m.canonical_name for m in existing.medications if m.canonical_name]
    
    resolved_meds = []
    for m in existing.medications:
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
    for f in existing.findings:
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
    for r in existing.review_items:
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
        request_id=existing.id,
        status=existing.status,
        phase4_called=existing.phase4_called,
        overall_status=existing.overall_status,
        reason=existing.reason,
        medications_input=[m.raw_text for m in existing.medications],
        canonical_medications=canonical_meds,
        resolved_medications=resolved_meds,
        review_items=review_items,
        detected_issues=[existing.reason] if existing.reason else [],
        pair_findings=pair_findings,
        duplicate_findings=[],
        audit_record=None,
        audit_identifier=existing.id,
        processing_metadata=ProcessingMetadata(
            request_id=existing.id,
            input_type=existing.input_type,
            pipeline_processing_time_ms=existing.pipeline_processing_time_ms,
            phase4_processing_time_ms=existing.phase4_processing_time_ms,
            total_time_ms=existing.total_time_ms,
            pages_processed=existing.pages_processed
        )
    )


def _persist_analysis_transaction(
    response: AnalyzeResponse,
    db: Optional[Session],
    user_id: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    file_metadata: Optional[Dict[str, Any]] = None,
    client_ip: Optional[str] = None
) -> None:
    """
    Persist analysis, medications, findings, review items, and audit events in a single transaction.
    """
    if db is None:
        return

    try:
        analysis_repo = AnalysisRepository(db)
        audit_repo = AuditRepository(db)

        meds_data = [
            {
                "raw_text": m.canonical_name,
                "canonical_name": m.canonical_name,
                "display_name": m.display_name,
                "pubchem_cid": m.pubchem_cid,
                "atc_codes": m.atc_codes,
                "occurrence_count": m.occurrence_count,
                "strengths": m.strengths,
                "frequencies": m.frequencies,
                "has_conflict": m.has_conflict,
                "requires_review": m.requires_review,
                "review_reasons": m.review_reasons,
                "resolution_status": "RESOLVED",
                "resolution_confidence": 1.0,
                "source_type": response.processing_metadata.input_type,
                "source_page": 1
            }
            for m in response.resolved_medications
        ]

        findings_data = [
            {
                "pair_id": f.pair_id,
                "drug_a_raw": f.drug_a_raw,
                "drug_b_raw": f.drug_b_raw,
                "drug_a_canonical": f.drug_a_canonical,
                "drug_b_canonical": f.drug_b_canonical,
                "decision": f.decision,
                "confidence": f.confidence,
                "evidence_status": f.evidence_status,
                "model_probability": f.model_probability,
                "requires_professional_review": f.requires_professional_review,
                "explanation_summary": f.explanation_summary,
                "clinical_evidence": f.clinical_evidence,
                "why_flagged": f.why_flagged,
                "uncertainty_notes": f.uncertainty_notes
            }
            for f in response.pair_findings
        ]

        reviews_data = [
            {
                "candidate_id": r.candidate_id,
                "raw_text": r.raw_text,
                "status": r.status,
                "reason": r.reason,
                "candidates": r.candidates,
                "source_page": r.source_page
            }
            for r in response.review_items
        ]

        analysis_repo.create(
            analysis_id=response.request_id,
            input_type=response.processing_metadata.input_type,
            status=response.status,
            overall_status=response.overall_status,
            phase4_called=response.phase4_called,
            phase4_eligible=response.phase4_called,
            user_id=user_id,
            reason=response.reason,
            idempotency_key=idempotency_key,
            pipeline_processing_time_ms=response.processing_metadata.pipeline_processing_time_ms,
            phase4_processing_time_ms=response.processing_metadata.phase4_processing_time_ms or 0.0,
            total_time_ms=response.processing_metadata.total_time_ms,
            pages_processed=response.processing_metadata.pages_processed,
            medications=meds_data,
            findings=findings_data,
            review_items=reviews_data,
            file_metadata=file_metadata
        )

        # Audit event
        event_type = "ANALYSIS_COMPLETED" if response.phase4_called else "ANALYSIS_REVIEW_REQUIRED"
        audit_repo.record_event(
            event_type=event_type,
            user_id=user_id,
            analysis_id=response.request_id,
            ip_address=client_ip,
            metadata={
                "input_type": response.processing_metadata.input_type,
                "status": response.status,
                "overall_status": response.overall_status,
                "medication_count": len(response.canonical_medications),
                "finding_count": len(response.pair_findings),
                "review_item_count": len(response.review_items),
                "idempotency_key": idempotency_key
            }
        )
        db.commit()
    except Exception as e:
        db.rollback()
        logger.warning(f"Database persistence warning: {e}")


def _execute_phase4_or_block(
    plist: PrescriptionMedicationList,
    request_id: str,
    input_type: str,
    medications_input: List[str],
    patient_context: Optional[Dict[str, Any]],
    pipeline_time_ms: float,
    start_time: float,
    safety_engine: SafetyEngine
) -> AnalyzeResponse:
    """
    SAFETY-CRITICAL HANDOFF GATE:
    Only inputs satisfying processing_complete == True AND phase4_eligible == True
    are allowed to call SafetyEngine.to_phase4_input().
    """
    resolved_meds_resp = _build_resolved_medications(plist)
    review_items = _build_review_items(plist)

    # Empty Prescription Case
    if plist.overall_status == PrescriptionStatus.EMPTY or len(medications_input) == 0:
        total_time_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return AnalyzeResponse(
            request_id=request_id,
            status=PrescriptionStatus.EMPTY.value,
            phase4_called=False,
            overall_status="NO_DOCUMENTED_INTERACTION",
            reason="No medication entities detected or provided in input.",
            medications_input=medications_input,
            canonical_medications=[],
            resolved_medications=[],
            review_items=review_items,
            detected_issues=["Empty medication input"],
            pair_findings=[],
            duplicate_findings=[],
            audit_record=None,
            audit_identifier=None,
            processing_metadata=ProcessingMetadata(
                request_id=request_id,
                input_type=input_type,
                pipeline_processing_time_ms=round(pipeline_time_ms, 2),
                phase4_processing_time_ms=0.0,
                total_time_ms=total_time_ms,
                pages_processed=plist.page_count
            )
        )

    # Blocked Handoff Case (Safety Gate Activated)
    if not (plist.processing_complete and plist.phase4_eligible):
        total_time_ms = round((time.perf_counter() - start_time) * 1000, 2)
        reason_str = "; ".join(plist.review_reasons) if plist.review_reasons else "Clinical review required prior to safety analysis."
        
        detected_issues = list(plist.review_reasons)
        if not plist.processing_complete:
            detected_issues.append("Document ingestion incomplete or page extraction failed")
        if len(plist.unresolved_medications) > 0:
            detected_issues.append(f"{len(plist.unresolved_medications)} unresolved medication(s)")
        if len(plist.ambiguous_medications) > 0:
            detected_issues.append(f"{len(plist.ambiguous_medications)} ambiguous medication(s)")

        return AnalyzeResponse(
            request_id=request_id,
            status="REVIEW_REQUIRED",
            phase4_called=False,
            overall_status="REVIEW_REQUIRED",
            reason=reason_str,
            medications_input=medications_input,
            canonical_medications=[m.canonical_name for m in plist.resolved_medications],
            resolved_medications=resolved_meds_resp,
            review_items=review_items,
            detected_issues=detected_issues,
            pair_findings=[],
            duplicate_findings=[],
            audit_record=None,
            audit_identifier=None,
            processing_metadata=ProcessingMetadata(
                request_id=request_id,
                input_type=input_type,
                pipeline_processing_time_ms=round(pipeline_time_ms, 2),
                phase4_processing_time_ms=0.0,
                total_time_ms=total_time_ms,
                pages_processed=plist.page_count
            )
        )

    # Eligible Handoff to Phase 4 SafetyEngine
    phase4_start = time.perf_counter()
    # Protected call: gate invariant verified before conversion
    canonical_drugs = plist.to_phase4_input()
    safety_resp: SafetyAnalysisResponse = safety_engine.analyze_medications(
        medications=canonical_drugs,
        patient_context=patient_context
    )
    phase4_time_ms = round((time.perf_counter() - phase4_start) * 1000, 2)
    total_time_ms = round((time.perf_counter() - start_time) * 1000, 2)

    # Live Evidence Enrichment Layer (Phase 11)
    live_ev_regimen = None
    pair_live_ev_map = {}
    try:
        live_service = get_live_evidence_service()
        live_result = live_service.enrich_regimen(
            medications=canonical_drugs,
            pair_findings=safety_resp.findings
        )
        
        # Build pair live evidence response map
        for p_key, p_val in live_result.pairs.items():
            fda_items = [
                LiveEvidenceItemResponse(
                    source=item.source,
                    evidence_type=item.evidence_type,
                    title=item.title,
                    summary=item.summary,
                    source_identifier=item.source_identifier,
                    source_url=item.source_url,
                    retrieved_at=item.retrieved_at,
                    stale=item.stale
                )
                for item in p_val.fda_evidence_items
            ]
            pair_live_ev_map[p_key] = LivePairEvidenceResponse(
                pair_id=p_val.pair_id,
                drug_a=p_val.drug_a,
                drug_b=p_val.drug_b,
                pair_evidence_status=p_val.pair_evidence_status.value,
                direct_evidence_found=p_val.direct_evidence_found,
                local_ddi_present=p_val.local_ddi_present,
                local_ddi_outcomes=p_val.local_ddi_outcomes,
                fda_evidence_items=fda_items,
                reconciliation_summary=p_val.reconciliation_summary,
                limitations=p_val.limitations
            )

        # Build identities map
        identities_map = {}
        for drug_k, id_val in live_result.identities.items():
            identities_map[drug_k] = LiveIdentityResponse(
                provider=id_val.source,
                status=id_val.resolution_status.value,
                normalized_name=id_val.normalized_name,
                rxcui=id_val.rxcui,
                ingredient_names=id_val.ingredient_names,
                tty=id_val.tty,
                retrieved_at=id_val.retrieved_at,
                stale=id_val.stale
            )

        live_ev_regimen = LiveEvidenceRegimenResponse(
            identities=identities_map,
            pairs=pair_live_ev_map,
            availability=live_result.availability,
            regimen_limitations=live_result.regimen_limitations
        )
    except Exception as e:
        logger.warning(f"Live evidence enrichment notice: {e}")

    # Gemini AI Real-Time Reasoning Layer
    gemini_regimen_resp = None
    pair_gemini_map = {}
    try:
        gemini_service = get_gemini_service()
        if gemini_service.is_available():
            gemini_result = gemini_service.analyze_regimen(
                pair_findings=safety_resp.findings,
                live_evidence_regimen=live_ev_regimen,
                canonical_medications=canonical_drugs
            )
            for p_id, p_assess in gemini_result.pair_assessments.items():
                conf_val = None
                if p_assess.confidence_rating is not None:
                    conf_val = p_assess.confidence_rating.value if hasattr(p_assess.confidence_rating, "value") else str(p_assess.confidence_rating)
                pair_gemini_map[p_id] = GeminiPairAssessmentResponse(
                    pair_id=p_assess.pair_id,
                    drug_a=p_assess.drug_a,
                    drug_b=p_assess.drug_b,
                    assessment=p_assess.assessment,
                    existing_engine_result=p_assess.existing_engine_result,
                    gemini_agreement=p_assess.gemini_agreement,
                    assessment_source=p_assess.assessment_source,
                    confidence_rating=conf_val,
                    reasoning_summary=p_assess.reasoning_summary,
                    evidence_used=p_assess.evidence_used,
                    uncertainty=p_assess.uncertainty,
                    pharmacological_mechanism=p_assess.pharmacological_mechanism,
                    inconsistencies_detected=p_assess.inconsistencies_detected,
                    evidence_gaps_identified=p_assess.evidence_gaps_identified,
                    requires_professional_review=p_assess.requires_professional_review
                )
            gemini_regimen_resp = GeminiRegimenAssessmentResponse(
                telemetry=GeminiTelemetryResponse(
                    status=gemini_result.telemetry.status.value if hasattr(gemini_result.telemetry.status, "value") else str(gemini_result.telemetry.status),
                    model_used=gemini_result.telemetry.model_used,
                    latency_ms=gemini_result.telemetry.latency_ms,
                    timestamp=gemini_result.telemetry.timestamp,
                    error_category=gemini_result.telemetry.error_category,
                    http_status=gemini_result.telemetry.http_status,
                    raw_error_message=gemini_result.telemetry.raw_error_message
                ),
                overall_consensus=gemini_result.overall_consensus,
                regimen_agreement=gemini_result.regimen_agreement,
                assessment_source=gemini_result.assessment_source,
                pair_assessments=pair_gemini_map,
                regimen_summary=gemini_result.regimen_summary,
                limitations=gemini_result.limitations,
                disclaimer=gemini_result.disclaimer
            )
    except Exception as e:
        logger.warning(f"Gemini reasoning layer notice: {e}")

    # Format findings preserving Phase 4 structures
    pair_findings = [
        PairFindingResponse(
            pair_id=f.pair_id,
            drug_a_raw=f.drug_a_raw,
            drug_b_raw=f.drug_b_raw,
            drug_a_canonical=f.drug_a_canonical,
            drug_b_canonical=f.drug_b_canonical,
            decision=f.decision.value,
            confidence=f.confidence.value,
            evidence_status=f.evidence_status.value,
            model_probability=f.model_probability,
            requires_professional_review=f.requires_professional_review,
            explanation_summary=f.explanation.summary if f.explanation else "",
            clinical_evidence=f.explanation.clinical_evidence if f.explanation else [],
            why_flagged=f.explanation.why_flagged if f.explanation else [],
            uncertainty_notes=f.explanation.uncertainty_notes if f.explanation else [],
            live_evidence=pair_live_ev_map.get(f.pair_id),
            gemini=pair_gemini_map.get(f.pair_id)
        )
        for f in safety_resp.findings
    ]

    duplicate_findings = [
        DuplicateFindingResponse(
            duplicate_type=d.duplicate_type.value,
            drug_a=d.drug_a,
            drug_b=d.drug_b,
            atc_code=d.atc_code,
            clinical_description=d.clinical_description,
            review_recommendation=d.review_recommendation
        )
        for d in safety_resp.duplicates
    ]

    audit_rec = safety_resp.audit_record
    audit_resp = AuditRecordResponse(
        audit_id=audit_rec.audit_id,
        timestamp_utc=audit_rec.timestamp_utc,
        engine_version=audit_rec.engine_version,
        input_medications=audit_rec.input_medications,
        normalized_medications=audit_rec.normalized_medications,
        pair_count=audit_rec.pair_count,
        critical_count=audit_rec.critical_count,
        advisory_count=audit_rec.advisory_count,
        review_count=audit_rec.review_count,
        no_documented_interaction_count=audit_rec.no_documented_interaction_count,
        duplicate_count=audit_rec.duplicate_count,
        overall_status=audit_rec.overall_status.value,
        requires_professional_review=audit_rec.requires_professional_review
    )

    detected_issues = []
    if safety_resp.overall_status.value in ["CRITICAL", "ADVISORY", "REVIEW"]:
        detected_issues.append(f"Regimen safety decision: {safety_resp.overall_status.value}")
    for d in safety_resp.duplicates:
        detected_issues.append(f"Duplicate therapy: {d.drug_a} & {d.drug_b} ({d.duplicate_type.value})")

    return AnalyzeResponse(
        request_id=request_id,
        status="READY_FOR_SAFETY_ANALYSIS",
        phase4_called=True,
        overall_status=safety_resp.overall_status.value,
        reason=None,
        medications_input=medications_input,
        canonical_medications=canonical_drugs,
        resolved_medications=resolved_meds_resp,
        review_items=review_items,
        detected_issues=detected_issues,
        pair_findings=pair_findings,
        duplicate_findings=duplicate_findings,
        audit_record=audit_resp,
        audit_identifier=audit_rec.audit_id,
        live_evidence=live_ev_regimen,
        gemini_regimen=gemini_regimen_resp,
        processing_metadata=ProcessingMetadata(
            request_id=request_id,
            input_type=input_type,
            pipeline_processing_time_ms=round(pipeline_time_ms, 2),
            phase4_processing_time_ms=phase4_time_ms,
            total_time_ms=total_time_ms,
            pages_processed=plist.page_count
        )
    )


@router.post("/analyze/manual", response_model=AnalyzeResponse, summary="Analyze Manual Medication List")
def analyze_manual(
    payload: AnalyzeManualRequest,
    request: Request = None,
    pipeline: DocumentIngestionPipeline = Depends(get_ingestion_pipeline),
    safety_engine: SafetyEngine = Depends(get_safety_engine),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user)
) -> AnalyzeResponse:
    """
    Explicit endpoint for analyzing a structured manual medication list.
    Supports idempotency caching, PostgreSQL persistence, and audit tracking.
    """
    idempotency_key = None
    client_ip = None
    if request:
        idempotency_key = request.headers.get("Idempotency-Key") or request.headers.get("X-Idempotency-Key")
        client_ip = request.client.host if request.client else None

    # Idempotency cache check
    if db and idempotency_key:
        analysis_repo = AnalysisRepository(db)
        existing = analysis_repo.get_by_idempotency_key(idempotency_key)
        if existing:
            return _cached_analysis_to_response(existing)

    start_time = time.perf_counter()
    request_id = str(uuid.uuid4())

    pipe_start = time.perf_counter()
    plist = pipeline.ingest_manual(payload.medications, prescription_id=request_id)
    pipeline_time_ms = (time.perf_counter() - pipe_start) * 1000

    resp = _execute_phase4_or_block(
        plist=plist,
        request_id=request_id,
        input_type="manual",
        medications_input=payload.medications,
        patient_context=payload.patient_context,
        pipeline_time_ms=pipeline_time_ms,
        start_time=start_time,
        safety_engine=safety_engine
    )

    # Persist analysis
    _persist_analysis_transaction(
        response=resp,
        db=db,
        user_id=current_user.id if current_user else None,
        idempotency_key=idempotency_key,
        file_metadata=None,
        client_ip=client_ip
    )

    return resp


@router.post("/analyze/file", response_model=AnalyzeResponse, summary="Analyze Prescription Document (Image or PDF)")
async def analyze_file(
    file: UploadFile = File(..., description="Prescription image or PDF document"),
    request: Request = None,
    pipeline: DocumentIngestionPipeline = Depends(get_ingestion_pipeline),
    safety_engine: SafetyEngine = Depends(get_safety_engine),
    max_size: int = Depends(get_max_file_size),
    supported_exts: set = Depends(get_supported_extensions),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user)
) -> AnalyzeResponse:
    """
    Explicit endpoint for uploading and analyzing a prescription image or PDF document.
    Stores files in controlled storage, computes SHA-256 digests, and persists analysis records.
    """
    idempotency_key = None
    client_ip = None
    if request:
        idempotency_key = request.headers.get("Idempotency-Key") or request.headers.get("X-Idempotency-Key")
        client_ip = request.client.host if request.client else None

    # Idempotency check
    if db and idempotency_key:
        analysis_repo = AnalysisRepository(db)
        existing = analysis_repo.get_by_idempotency_key(idempotency_key)
        if existing:
            return _cached_analysis_to_response(existing)

    start_time = time.perf_counter()
    request_id = str(uuid.uuid4())

    filename = file.filename or ""
    ext = Path(filename).suffix.lower()

    if not ext or ext not in supported_exts:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file extension '{ext}'. Supported formats: {', '.join(sorted(supported_exts))}"
        )

    # Read and validate size and magic bytes
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty."
        )

    if len(content) > max_size:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File size ({len(content)} bytes) exceeds the maximum allowed limit of {max_size} bytes (15 MB)."
        )

    # Magic byte integrity check
    header = content[:16]
    if not _validate_magic_bytes(ext, header):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File content corrupted or does not match declared extension '{ext}'."
        )

    # Securely store in controlled storage
    file_metadata = None
    try:
        storage = FileStorageService()
        stored = storage.store_file(
            file_obj=content,
            original_filename=filename,
            content_type=file.content_type or "application/octet-stream"
        )
        file_metadata = {
            "original_filename": stored.original_filename,
            "content_type": stored.content_type,
            "size_bytes": stored.size_bytes,
            "sha256_hash": stored.sha256_hash,
            "storage_reference": stored.storage_reference
        }
    except Exception as e:
        logger.warning(f"Controlled file storage failed, falling back to temp file: {e}")

    # Write to temporary file for pipeline processing
    temp_dir = tempfile.gettempdir()
    temp_path = os.path.join(temp_dir, f"medisafe_rx_{uuid.uuid4()}{ext}")

    try:
        with open(temp_path, "wb") as f:
            f.write(content)

        pipe_start = time.perf_counter()
        plist = pipeline.ingest_file(temp_path, prescription_id=request_id)
        pipeline_time_ms = (time.perf_counter() - pipe_start) * 1000

        all_candidates = (
            [m.canonical_name for m in plist.resolved_medications] +
            [c.raw_text for c in plist.unresolved_medications] +
            [c.raw_text for c in plist.ambiguous_medications]
        )

        resp = _execute_phase4_or_block(
            plist=plist,
            request_id=request_id,
            input_type=f"file_{ext.replace('.', '')}",
            medications_input=all_candidates,
            patient_context=None,
            pipeline_time_ms=pipeline_time_ms,
            start_time=start_time,
            safety_engine=safety_engine
        )

        # Persist analysis
        _persist_analysis_transaction(
            response=resp,
            db=db,
            user_id=current_user.id if current_user else None,
            idempotency_key=idempotency_key,
            file_metadata=file_metadata,
            client_ip=client_ip
        )

        return resp
    finally:
        try:
            await file.close()
        except Exception:
            pass
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass


@router.post("/analyze", response_model=AnalyzeResponse, summary="Unified Medication Analysis Endpoint")
async def analyze_unified(
    request: Request,
    pipeline: DocumentIngestionPipeline = Depends(get_ingestion_pipeline),
    safety_engine: SafetyEngine = Depends(get_safety_engine),
    max_size: int = Depends(get_max_file_size),
    supported_exts: set = Depends(get_supported_extensions),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user)
) -> AnalyzeResponse:
    """
    Unified entry point handling both JSON manual requests and multipart/form-data uploads.
    Dispatches cleanly based on HTTP Content-Type header.
    """
    content_type = request.headers.get("content-type", "").lower()

    if "application/json" in content_type:
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Malformed or invalid JSON payload."
            )
        try:
            req_model = AnalyzeManualRequest(**body)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Request validation error: {str(e)}"
            )
        return analyze_manual(
            payload=req_model,
            request=request,
            pipeline=pipeline,
            safety_engine=safety_engine,
            db=db,
            current_user=current_user
        )

    elif "multipart/form-data" in content_type:
        form = await request.form()
        try:
            uploaded_file = form.get("file")
            if not uploaded_file or not hasattr(uploaded_file, "filename"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Missing file in multipart/form-data request. Form field 'file' is required."
                )
            return await analyze_file(
                file=uploaded_file,
                request=request,
                pipeline=pipeline,
                safety_engine=safety_engine,
                max_size=max_size,
                supported_exts=supported_exts,
                db=db,
                current_user=current_user
            )
        finally:
            try:
                await form.close()
            except Exception:
                pass

    else:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported Content-Type '{content_type}'. Must be 'application/json' or 'multipart/form-data'."
        )


@router.get("/evidence/{medication}", summary="Diagnostic Live Medication Evidence Probe")
def get_medication_evidence(
    medication: str,
    db: Session = Depends(get_db)
):
    """
    Diagnostic endpoint to inspect live RxNorm and openFDA labeling for a single medication entity.
    Protected against arbitrary URL proxying.
    """
    clean = medication.strip()
    if not clean or len(clean) > 100 or "/" in clean or "\\" in clean:
        raise HTTPException(status_code=400, detail="Invalid medication identifier.")

    from src.safety.live_evidence.service import LiveEvidenceService
    service = LiveEvidenceService(db=db)
    rxnorm_data = service.rxnorm_service.resolve_medication(clean)
    fda_data = service.openfda_service.get_drug_label(clean)

    return {
        "medication": clean,
        "rxnorm": rxnorm_data.model_dump(),
        "openfda": fda_data.model_dump()
    }

