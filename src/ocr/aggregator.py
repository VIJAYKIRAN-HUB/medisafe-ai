"""
MediSafe AI — Prescription-Level Aggregator & Medication List Constructor
Module: src/ocr/aggregator.py

Aggregates individual MedicationCandidate entities into a coherent, deduplicated,
provenance-preserving prescription-level medication list.

SAFETY BOUNDARIES & CONTRACTS:
1. Deduplicates multiple occurrences of the same canonical drug for interaction analysis.
2. Strictly preserves all source occurrences with spatial coordinates (BoundingBox), page,
   raw OCR text, strength, frequency, and dual confidence scores.
3. If conflicting strengths or frequencies appear for the same drug:
   → requires_review = True
   → status = PARTIAL_REVIEW
   → does NOT calculate total dosages or guess which is correct.
4. If ANY candidate is AMBIGUOUS, UNRESOLVED, or INVALID:
   → resolution_complete = False
   → phase4_eligible = False
   → requires_review = True
   → status = PARTIAL_REVIEW (or EMPTY)
5. Generates unique interaction pairs only from unique RESOLVED canonical drugs:
   → strict canonical ordering: drug_a < drug_b
   → zero self-pairs (A-A)
   → zero reverse duplicate pairs (B-A)
   → full two-sided provenance tracking back to OCR bounding boxes.
6. Deterministic status model:
   → EMPTY, PARTIAL_REVIEW, READY_FOR_SAFETY_ANALYSIS
   → READY_FOR_SAFETY_ANALYSIS means input completeness only; NEVER termed "SAFE".
7. ZERO clinical decision making: does not assess drug safety, run ML models, or prescribe.
"""

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Dict, List, Optional, Any, Set, Tuple
import uuid
import re

from src.ocr.schemas import (
    BoundingBox,
    MedicationCandidate,
    ResolutionStatus
)


class PrescriptionStatus(str, Enum):
    """Prescription-level resolution lifecycle status."""
    EMPTY = "EMPTY"
    PARTIAL_REVIEW = "PARTIAL_REVIEW"
    READY_FOR_SAFETY_ANALYSIS = "READY_FOR_SAFETY_ANALYSIS"


@dataclass
class MedicationOccurrence:
    """Fine-grained single occurrence of a medication token in prescription source."""
    raw_text: str
    candidate_drug: Optional[str] = None
    strength: Optional[str] = None
    frequency: Optional[str] = None
    source_page: Optional[int] = 1
    source_bbox: Optional[BoundingBox] = None
    ocr_confidence: Optional[float] = None
    resolution_confidence: Optional[float] = None
    candidate_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        if self.source_bbox:
            d["source_bbox"] = self.source_bbox.to_dict()
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MedicationOccurrence":
        bbox_data = data.get("source_bbox")
        bbox = BoundingBox.from_dict(bbox_data) if bbox_data else None
        return cls(
            raw_text=str(data["raw_text"]),
            candidate_drug=data.get("candidate_drug"),
            strength=data.get("strength"),
            frequency=data.get("frequency"),
            source_page=data.get("source_page", 1),
            source_bbox=bbox,
            ocr_confidence=data.get("ocr_confidence"),
            resolution_confidence=data.get("resolution_confidence"),
            candidate_id=data.get("candidate_id")
        )

    @classmethod
    def from_candidate(cls, cand: MedicationCandidate) -> "MedicationOccurrence":
        return cls(
            raw_text=cand.raw_text,
            candidate_drug=cand.candidate_drug,
            strength=cand.strength,
            frequency=cand.frequency,
            source_page=cand.source_page,
            source_bbox=cand.source_bbox,
            ocr_confidence=cand.ocr_confidence,
            resolution_confidence=cand.resolution_confidence,
            candidate_id=cand.candidate_id
        )


@dataclass
class ResolvedMedication:
    """Aggregated canonical medication entity with deduplicated occurrences and conflict audit."""
    canonical_name: str
    display_name: Optional[str] = None
    pubchem_cid: Optional[str] = None
    atc_codes: List[str] = field(default_factory=list)
    occurrences: List[MedicationOccurrence] = field(default_factory=list)
    occurrence_count: int = 1
    strengths: List[str] = field(default_factory=list)
    frequencies: List[str] = field(default_factory=list)
    has_strength_conflict: bool = False
    has_frequency_conflict: bool = False
    requires_review: bool = False
    review_reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["occurrences"] = [occ.to_dict() for occ in self.occurrences]
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ResolvedMedication":
        occs = [MedicationOccurrence.from_dict(o) for o in data.get("occurrences", [])]
        return cls(
            canonical_name=str(data["canonical_name"]),
            display_name=data.get("display_name"),
            pubchem_cid=data.get("pubchem_cid"),
            atc_codes=list(data.get("atc_codes", [])),
            occurrences=occs,
            occurrence_count=int(data.get("occurrence_count", len(occs))),
            strengths=list(data.get("strengths", [])),
            frequencies=list(data.get("frequencies", [])),
            has_strength_conflict=bool(data.get("has_strength_conflict", False)),
            has_frequency_conflict=bool(data.get("has_frequency_conflict", False)),
            requires_review=bool(data.get("requires_review", False)),
            review_reasons=list(data.get("review_reasons", []))
        )


@dataclass
class MedicationPairItem:
    """Traceable candidate drug pair generated for downstream interaction analysis."""
    drug_a_canonical: str
    drug_b_canonical: str
    pair_id: str
    drug_a_sources: List[Dict[str, Any]] = field(default_factory=list)
    drug_b_sources: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MedicationPairItem":
        return cls(
            drug_a_canonical=str(data["drug_a_canonical"]),
            drug_b_canonical=str(data["drug_b_canonical"]),
            pair_id=str(data["pair_id"]),
            drug_a_sources=list(data.get("drug_a_sources", [])),
            drug_b_sources=list(data.get("drug_b_sources", []))
        )


@dataclass
class PrescriptionSummary:
    """Prescription-level resolution statistics and safety gate metrics."""
    total_candidates: int
    resolved_count: int
    ambiguous_count: int
    unresolved_count: int
    invalid_count: int
    unique_canonical_count: int
    duplicate_occurrence_count: int
    generated_pair_count: int
    requires_review: bool
    phase4_eligible: bool
    overall_status: PrescriptionStatus

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["overall_status"] = self.overall_status.value
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PrescriptionSummary":
        status = PrescriptionStatus(data["overall_status"])
        return cls(
            total_candidates=int(data["total_candidates"]),
            resolved_count=int(data["resolved_count"]),
            ambiguous_count=int(data["ambiguous_count"]),
            unresolved_count=int(data["unresolved_count"]),
            invalid_count=int(data.get("invalid_count", 0)),
            unique_canonical_count=int(data["unique_canonical_count"]),
            duplicate_occurrence_count=int(data["duplicate_occurrence_count"]),
            generated_pair_count=int(data["generated_pair_count"]),
            requires_review=bool(data["requires_review"]),
            phase4_eligible=bool(data["phase4_eligible"]),
            overall_status=status
        )


@dataclass
class PrescriptionMedicationList:
    """
    Top-level output of the prescription aggregation pipeline.
    Connects aggregated OCR medication candidates with the Phase 4 SafetyEngine boundary.
    """
    prescription_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    resolved_medications: List[ResolvedMedication] = field(default_factory=list)
    unresolved_medications: List[MedicationCandidate] = field(default_factory=list)
    ambiguous_medications: List[MedicationCandidate] = field(default_factory=list)
    invalid_medications: List[MedicationCandidate] = field(default_factory=list)
    generated_pairs: List[MedicationPairItem] = field(default_factory=list)
    overall_status: PrescriptionStatus = PrescriptionStatus.EMPTY
    resolution_complete: bool = False
    phase4_eligible: bool = False
    requires_review: bool = True
    review_reasons: List[str] = field(default_factory=list)
    summary: Optional[PrescriptionSummary] = None
    processing_complete: bool = True
    page_count: int = 1
    source_type: Optional[str] = None
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_phase4_input(self) -> List[str]:
        """
        Returns list of canonical drug names eligible for Phase 4 SafetyEngine ingestion.
        Raises ValueError if the prescription is not eligible for automatic analysis.
        """
        if not self.phase4_eligible or not self.processing_complete:
            reasons_str = "; ".join(self.review_reasons) if self.review_reasons else self.overall_status.value
            raise ValueError(
                f"Prescription is not eligible for automatic Phase 4 analysis (Status: {self.overall_status.value}, "
                f"processing_complete: {self.processing_complete}). Review required: {reasons_str}"
            )
        return [med.canonical_name for med in self.resolved_medications]

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "prescription_id": self.prescription_id,
            "resolved_medications": [m.to_dict() for m in self.resolved_medications],
            "unresolved_medications": [c.to_dict() for c in self.unresolved_medications],
            "ambiguous_medications": [c.to_dict() for c in self.ambiguous_medications],
            "invalid_medications": [c.to_dict() for c in self.invalid_medications],
            "generated_pairs": [p.to_dict() for p in self.generated_pairs],
            "overall_status": self.overall_status.value,
            "resolution_complete": self.resolution_complete,
            "phase4_eligible": self.phase4_eligible,
            "requires_review": self.requires_review,
            "review_reasons": list(self.review_reasons),
            "summary": self.summary.to_dict() if self.summary else None,
            "processing_complete": self.processing_complete,
            "page_count": self.page_count,
            "source_type": self.source_type,
            "errors": list(self.errors),
            "warnings": list(self.warnings)
        }
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PrescriptionMedicationList":
        res_meds = [ResolvedMedication.from_dict(m) for m in data.get("resolved_medications", [])]
        unres = [MedicationCandidate.from_dict(c) for c in data.get("unresolved_medications", [])]
        ambig = [MedicationCandidate.from_dict(c) for c in data.get("ambiguous_medications", [])]
        inv = [MedicationCandidate.from_dict(c) for c in data.get("invalid_medications", [])]
        pairs = [MedicationPairItem.from_dict(p) for p in data.get("generated_pairs", [])]
        summary = PrescriptionSummary.from_dict(data["summary"]) if data.get("summary") else None
        status = PrescriptionStatus(data.get("overall_status", PrescriptionStatus.EMPTY.value))

        return cls(
            prescription_id=str(data.get("prescription_id", str(uuid.uuid4()))),
            resolved_medications=res_meds,
            unresolved_medications=unres,
            ambiguous_medications=ambig,
            invalid_medications=inv,
            generated_pairs=pairs,
            overall_status=status,
            resolution_complete=bool(data.get("resolution_complete", False)),
            phase4_eligible=bool(data.get("phase4_eligible", False)),
            requires_review=bool(data.get("requires_review", True)),
            review_reasons=list(data.get("review_reasons", [])),
            summary=summary,
            processing_complete=bool(data.get("processing_complete", True)),
            page_count=int(data.get("page_count", 1)),
            source_type=data.get("source_type"),
            errors=list(data.get("errors", [])),
            warnings=list(data.get("warnings", []))
        )


def _normalize_value_for_conflict(val: Optional[str]) -> Optional[str]:
    """Helper to normalize strength/frequency strings for conflict detection."""
    if not val:
        return None
    cleaned = val.strip().lower()
    return re.sub(r"\s+", "", cleaned)


class PrescriptionAggregator:
    """
    Deterministic prescription-level aggregation engine.
    Constructs a deduplicated, provenance-preserving medication list and evaluates
    downstream Phase 4 eligibility.
    """

    def aggregate_candidates(
        self,
        candidates: List[MedicationCandidate],
        prescription_id: Optional[str] = None
    ) -> PrescriptionMedicationList:
        """
        Aggregate a list of normalized MedicationCandidate objects into a structured
        PrescriptionMedicationList.
        """
        pid = prescription_id or str(uuid.uuid5(uuid.NAMESPACE_URL, f"medisafe://prescription/{len(candidates)}/{','.join(c.raw_text for c in candidates[:5])}"))

        if not candidates:
            summary = PrescriptionSummary(
                total_candidates=0,
                resolved_count=0,
                ambiguous_count=0,
                unresolved_count=0,
                invalid_count=0,
                unique_canonical_count=0,
                duplicate_occurrence_count=0,
                generated_pair_count=0,
                requires_review=True,
                phase4_eligible=False,
                overall_status=PrescriptionStatus.EMPTY
            )
            return PrescriptionMedicationList(
                prescription_id=pid,
                resolved_medications=[],
                unresolved_medications=[],
                ambiguous_medications=[],
                invalid_medications=[],
                generated_pairs=[],
                overall_status=PrescriptionStatus.EMPTY,
                resolution_complete=False,
                phase4_eligible=False,
                requires_review=True,
                review_reasons=["No medication could be reliably extracted from the provided source."],
                summary=summary
            )

        resolved_by_canon: Dict[str, List[MedicationCandidate]] = {}
        unresolved_cands: List[MedicationCandidate] = []
        ambiguous_cands: List[MedicationCandidate] = []
        invalid_cands: List[MedicationCandidate] = []

        # 1. Partition candidates by status
        for cand in candidates:
            if cand.resolution_status == ResolutionStatus.RESOLVED:
                if cand.canonical_name:
                    canon = cand.canonical_name.strip().lower()
                    resolved_by_canon.setdefault(canon, []).append(cand)
                else:
                    unresolved_cands.append(cand)
            elif cand.resolution_status == ResolutionStatus.AMBIGUOUS:
                ambiguous_cands.append(cand)
            elif cand.resolution_status == ResolutionStatus.INVALID:
                invalid_cands.append(cand)
            else:
                unresolved_cands.append(cand)

        # 2. Build aggregated resolved medications & check intra-medication conflicts
        resolved_meds: List[ResolvedMedication] = []
        total_resolved_occurrences = 0

        # Sort canonical names alphabetically for determinism
        sorted_canons = sorted(resolved_by_canon.keys())

        for canon in sorted_canons:
            cand_group = resolved_by_canon[canon]
            total_resolved_occurrences += len(cand_group)

            first = cand_group[0]
            display_name = first.display_name or canon.title()
            pubchem_cid = first.pubchem_cid
            atc_codes = list(first.atc_codes)

            occurrences: List[MedicationOccurrence] = [
                MedicationOccurrence.from_candidate(c) for c in cand_group
            ]

            # Detect strengths and potential conflicts
            raw_strengths: List[str] = [c.strength for c in cand_group if c.strength and c.strength.strip()]
            unique_raw_strengths = list(dict.fromkeys(raw_strengths))
            norm_strengths = set(_normalize_value_for_conflict(s) for s in raw_strengths if s)
            has_strength_conflict = len(norm_strengths) > 1

            # Detect frequencies and potential conflicts
            raw_frequencies: List[str] = [c.frequency for c in cand_group if c.frequency and c.frequency.strip()]
            unique_raw_frequencies = list(dict.fromkeys(raw_frequencies))
            norm_frequencies = set(_normalize_value_for_conflict(f) for f in raw_frequencies if f)
            has_frequency_conflict = len(norm_frequencies) > 1

            med_review_reasons: List[str] = []
            med_requires_review = False

            if has_strength_conflict:
                med_requires_review = True
                med_review_reasons.append(
                    f"Multiple source entries contain conflicting strengths for canonical '{canon}': "
                    f"{unique_raw_strengths}."
                )

            if has_frequency_conflict:
                med_requires_review = True
                med_review_reasons.append(
                    f"Multiple source entries contain conflicting frequencies for canonical '{canon}': "
                    f"{unique_raw_frequencies}."
                )

            res_med = ResolvedMedication(
                canonical_name=canon,
                display_name=display_name,
                pubchem_cid=pubchem_cid,
                atc_codes=atc_codes,
                occurrences=occurrences,
                occurrence_count=len(occurrences),
                strengths=unique_raw_strengths,
                frequencies=unique_raw_frequencies,
                has_strength_conflict=has_strength_conflict,
                has_frequency_conflict=has_frequency_conflict,
                requires_review=med_requires_review,
                review_reasons=med_review_reasons
            )
            resolved_meds.append(res_med)

        # 3. Generate canonical interaction pairs with source provenance
        generated_pairs: List[MedicationPairItem] = []
        n_res = len(resolved_meds)
        for i in range(n_res):
            for j in range(i + 1, n_res):
                med_a = resolved_meds[i]
                med_b = resolved_meds[j]
                # Guaranteed med_a.canonical_name < med_b.canonical_name since sorted_canons is sorted
                pair_id = f"{med_a.canonical_name}||{med_b.canonical_name}"
                pair_item = MedicationPairItem(
                    drug_a_canonical=med_a.canonical_name,
                    drug_b_canonical=med_b.canonical_name,
                    pair_id=pair_id,
                    drug_a_sources=[occ.to_dict() for occ in med_a.occurrences],
                    drug_b_sources=[occ.to_dict() for occ in med_b.occurrences]
                )
                generated_pairs.append(pair_item)

        # 4. Global prescription-level status and review evaluation
        prescription_review_reasons: List[str] = []

        # Check for unmapped/ambiguous items
        if ambiguous_cands:
            ambig_names = [c.candidate_drug or c.raw_text for c in ambiguous_cands]
            prescription_review_reasons.append(
                f"Prescription contains {len(ambiguous_cands)} ambiguous candidate(s) requiring verification: {ambig_names}."
            )

        if unresolved_cands:
            unres_names = [c.candidate_drug or c.raw_text for c in unresolved_cands]
            prescription_review_reasons.append(
                f"Prescription contains {len(unresolved_cands)} unresolved candidate(s) requiring verification: {unres_names}."
            )

        if invalid_cands:
            inv_names = [c.candidate_drug or c.raw_text for c in invalid_cands]
            prescription_review_reasons.append(
                f"Prescription contains {len(invalid_cands)} invalid non-pharmaceutical item(s): {inv_names}."
            )

        # Check for conflicts within resolved medications
        for m in resolved_meds:
            if m.requires_review:
                prescription_review_reasons.extend(m.review_reasons)

        # Overall Status Determination
        has_blocking_items = (
            len(ambiguous_cands) > 0 or
            len(unresolved_cands) > 0 or
            len(invalid_cands) > 0 or
            any(m.requires_review for m in resolved_meds)
        )

        if len(resolved_meds) == 0 and not has_blocking_items:
            overall_status = PrescriptionStatus.EMPTY
            resolution_complete = False
            phase4_eligible = False
            requires_review = True
            prescription_review_reasons.append("No medication candidates identified.")
        elif has_blocking_items or len(resolved_meds) == 0:
            overall_status = PrescriptionStatus.PARTIAL_REVIEW
            resolution_complete = False
            phase4_eligible = False
            requires_review = True
        else:
            overall_status = PrescriptionStatus.READY_FOR_SAFETY_ANALYSIS
            resolution_complete = True
            phase4_eligible = True
            requires_review = False

        duplicate_occurrences = total_resolved_occurrences - len(resolved_meds)

        summary = PrescriptionSummary(
            total_candidates=len(candidates),
            resolved_count=total_resolved_occurrences,
            ambiguous_count=len(ambiguous_cands),
            unresolved_count=len(unresolved_cands),
            invalid_count=len(invalid_cands),
            unique_canonical_count=len(resolved_meds),
            duplicate_occurrence_count=duplicate_occurrences,
            generated_pair_count=len(generated_pairs),
            requires_review=requires_review,
            phase4_eligible=phase4_eligible,
            overall_status=overall_status
        )

        return PrescriptionMedicationList(
            prescription_id=pid,
            resolved_medications=resolved_meds,
            unresolved_medications=unresolved_cands,
            ambiguous_medications=ambiguous_cands,
            invalid_medications=invalid_cands,
            generated_pairs=generated_pairs,
            overall_status=overall_status,
            resolution_complete=resolution_complete,
            phase4_eligible=phase4_eligible,
            requires_review=requires_review,
            review_reasons=prescription_review_reasons,
            summary=summary
        )


def aggregate_candidates(
    candidates: List[MedicationCandidate],
    prescription_id: Optional[str] = None
) -> PrescriptionMedicationList:
    """Convenience functional interface for prescription aggregation."""
    aggregator = PrescriptionAggregator()
    return aggregator.aggregate_candidates(candidates, prescription_id=prescription_id)
