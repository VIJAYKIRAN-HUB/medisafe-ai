"""
MediSafe AI — Drug Name Normalization & Resolution Engine
Module: src/ocr/normalizer.py

Implements deterministic resolution of OCR MedicationCandidate entities against the
project's authoritative drug ontology (data/processed/drug_master.csv).

SAFETY-CRITICAL BOUNDARIES:
1. Reuses the project's authoritative drug master catalog. Zero second ontologies.
2. Conservative resolution: NEVER silently guess or substitute drug identities.
3. If an extraction is ambiguous or unmapped:
   → AMBIGUOUS or UNRESOLVED
   → requires_review = True
   → blocked from automatic downstream Phase 4 SafetyEngine ingestion.
4. Confidence separation:
   - ocr_confidence: visual OCR recognition quality
   - resolution_confidence: ontology mapping certainty
   These must NEVER be merged into a single score.
5. Strict provenance preservation: raw_text, candidate_drug, source_bbox, source_page,
   and OCR confidence remain completely untouched.
6. NO clinical interpretation: does not assess drug interactions, calculate dosages,
   diagnose disease, or prescribe treatments.
"""

import re
import difflib
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import replace

from src.safety.normalizer import (
    DrugNormalizer,
    normalize_text,
    canonicalize_drug,
    is_pharma_drug,
    parse_atc_codes
)
from src.ocr.schemas import (
    MedicationCandidate,
    ResolutionStatus,
    ExtractionResult,
    ProcessingStatus
)

# Default matching policy parameters
DEFAULT_SIMILARITY_THRESHOLD = 0.85
DEFAULT_AMBIGUITY_MARGIN = 0.10


class CandidateNormalizer:
    """
    Deterministic drug candidate resolver and ontology mapping engine.
    Processes MedicationCandidate instances through a 5-stage deterministic pipeline:
    - Stage 0: Pre-checks (missing text, empty strings, non-pharma blocklist)
    - Stage 1: Exact canonical match (lowercase key lookup)
    - Stage 2: Deterministic authoritative alias match (brand/display names in catalog)
    - Stage 3: Safe textual normalization (punctuation stripping, spacing collapse)
    - Stage 4: Controlled fuzzy matching with strict threshold & ambiguity margin
    """

    def __init__(
        self,
        drug_master_path: Optional[Path] = None,
        similarity_threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
        ambiguity_margin: float = DEFAULT_AMBIGUITY_MARGIN
    ):
        self.safety_normalizer = DrugNormalizer(drug_master_path=drug_master_path)
        self.similarity_threshold = float(similarity_threshold)
        self.ambiguity_margin = float(ambiguity_margin)

        # Reference canonical catalog and alias lookups from authoritative DrugNormalizer
        self._canonical_catalog: Dict[str, Dict[str, Any]] = self.safety_normalizer._canonical_catalog
        self._display_name_lookup: Dict[str, str] = self.safety_normalizer._display_name_lookup

        # Pre-index candidates for fast, length-bounded fuzzy matching
        self._all_targets: List[Tuple[str, str]] = []  # (search_str_lower, canonical_name)
        self._build_fuzzy_index()

    def _build_fuzzy_index(self) -> None:
        """Index canonical names and display name aliases for deterministic search."""
        indexed: Dict[str, str] = {}
        # Add all canonical names
        for canon in self._canonical_catalog:
            indexed[canon.lower()] = canon

        # Add all display name aliases
        for disp_lower, canon in self._display_name_lookup.items():
            if disp_lower not in indexed:
                indexed[disp_lower] = canon

        self._all_targets = [(k, v) for k, v in indexed.items()]

    def _safe_text_clean(self, text: str) -> str:
        """Strip surrounding punctuation and extraneous whitespace."""
        cleaned = normalize_text(text)
        # Strip surrounding punctuation characters: .,:;!?-*#"()[]{}'
        cleaned = re.sub(r"^[\s.,:;!*#\"'()\[\]{}]+|[\s.,:;!*#\"'()\[\]{}]+$", "", cleaned)
        return cleaned.strip()

    def _fuzzy_match(self, query: str) -> Tuple[Optional[str], float, float, List[Tuple[str, float]]]:
        """
        Perform controlled fuzzy match against authoritative ontology targets.
        Groups matches by canonical drug identity to prevent alias self-competition.
        
        Returns:
            best_canonical: Canonical drug name of top candidate (or None)
            best_score: Top similarity score in [0.0, 1.0]
            second_score: Second-best distinct canonical score in [0.0, 1.0]
            close_matches: List of (canonical_name, score) for top candidate drugs
        """
        q_len = len(query)
        if q_len == 0:
            return None, 0.0, 0.0, []

        # Mathematical length bounding:
        # For ratio >= threshold, target length must be within [q_len * (threshold/(2-threshold)), q_len * ((2-threshold)/threshold)]
        min_len = int(q_len * (self.similarity_threshold / (2.0 - self.similarity_threshold)))
        max_len = int(q_len * ((2.0 - self.similarity_threshold) / self.similarity_threshold)) + 1

        # Track max score per distinct canonical drug
        canonical_scores: Dict[str, float] = {}

        for target_str, canon in self._all_targets:
            t_len = len(target_str)
            if t_len < min_len or t_len > max_len:
                continue

            score = difflib.SequenceMatcher(None, query, target_str).ratio()
            if score > canonical_scores.get(canon, 0.0):
                canonical_scores[canon] = score

        if not canonical_scores:
            return None, 0.0, 0.0, []

        # Rank distinct canonical drugs descending by similarity score
        ranked = sorted(canonical_scores.items(), key=lambda x: x[1], reverse=True)
        best_canonical, best_score = ranked[0]
        second_score = ranked[1][1] if len(ranked) > 1 else 0.0

        # Close matches: all candidate drugs within ambiguity margin of best score
        close_matches = [
            (c, s) for c, s in ranked
            if s >= self.similarity_threshold and (best_score - s) < self.ambiguity_margin
        ]

        return best_canonical, best_score, second_score, close_matches

    def resolve_candidate(self, candidate: MedicationCandidate) -> MedicationCandidate:
        """
        Resolve a single MedicationCandidate against the authoritative ontology.
        Returns a newly updated MedicationCandidate with resolution status, confidence,
        enriched metadata, and preserved provenance.
        """
        # =======================================================================
        # Stage 0: Pre-checks & Edge Cases
        # =======================================================================
        raw_name = candidate.candidate_drug
        if raw_name is None or not str(raw_name).strip():
            return replace(
                candidate,
                canonical_name=None,
                display_name=None,
                pubchem_cid=None,
                atc_codes=[],
                resolution_status=ResolutionStatus.UNRESOLVED,
                resolution_confidence=0.0,
                requires_review=True,
                review_reason="No candidate drug name present in extraction.",
                possible_matches=[]
            )

        norm_str = normalize_text(raw_name)
        lower_str = norm_str.lower()

        # Non-drug blocklist validation (e.g. ethanol, water, oxygen, ions)
        if not is_pharma_drug(lower_str):
            return replace(
                candidate,
                canonical_name=None,
                display_name=None,
                pubchem_cid=None,
                atc_codes=[],
                resolution_status=ResolutionStatus.INVALID,
                resolution_confidence=0.0,
                requires_review=True,
                review_reason=f"Candidate '{raw_name}' identified as non-pharmaceutical chemical, dietary item, or ion.",
                possible_matches=[]
            )

        # =======================================================================
        # Stage 1: Exact Canonical Match
        # =======================================================================
        if lower_str in self._canonical_catalog:
            info = self._canonical_catalog[lower_str]
            return replace(
                candidate,
                canonical_name=info["canonical_name"],
                display_name=info["display_name"],
                pubchem_cid=info["pubchem_cid"],
                atc_codes=list(info["atc_codes"]),
                resolution_status=ResolutionStatus.RESOLVED,
                resolution_confidence=1.0,
                requires_review=False,
                review_reason=None,
                possible_matches=[]
            )

        # =======================================================================
        # Stage 2: Deterministic Authoritative Alias Match
        # =======================================================================
        if lower_str in self._display_name_lookup:
            target_canon = self._display_name_lookup[lower_str]
            info = self._canonical_catalog[target_canon]
            return replace(
                candidate,
                canonical_name=info["canonical_name"],
                display_name=info["display_name"],
                pubchem_cid=info["pubchem_cid"],
                atc_codes=list(info["atc_codes"]),
                resolution_status=ResolutionStatus.RESOLVED,
                resolution_confidence=0.98,
                requires_review=False,
                review_reason=None,
                possible_matches=[]
            )

        # =======================================================================
        # Stage 3: Safe Textual Normalization
        # =======================================================================
        cleaned_text = self._safe_text_clean(raw_name).lower()
        if cleaned_text and cleaned_text != lower_str:
            # Check cleaned against canonical catalog
            if cleaned_text in self._canonical_catalog:
                info = self._canonical_catalog[cleaned_text]
                return replace(
                    candidate,
                    canonical_name=info["canonical_name"],
                    display_name=info["display_name"],
                    pubchem_cid=info["pubchem_cid"],
                    atc_codes=list(info["atc_codes"]),
                    resolution_status=ResolutionStatus.RESOLVED,
                    resolution_confidence=0.98,
                    requires_review=False,
                    review_reason=None,
                    possible_matches=[]
                )
            # Check cleaned against display alias lookup
            if cleaned_text in self._display_name_lookup:
                target_canon = self._display_name_lookup[cleaned_text]
                info = self._canonical_catalog[target_canon]
                return replace(
                    candidate,
                    canonical_name=info["canonical_name"],
                    display_name=info["display_name"],
                    pubchem_cid=info["pubchem_cid"],
                    atc_codes=list(info["atc_codes"]),
                    resolution_status=ResolutionStatus.RESOLVED,
                    resolution_confidence=0.98,
                    requires_review=False,
                    review_reason=None,
                    possible_matches=[]
                )

        # =======================================================================
        # Stage 4: Controlled Fuzzy Matching
        # =======================================================================
        query_for_fuzzy = cleaned_text if cleaned_text else lower_str
        best_canon, best_score, second_score, close_matches = self._fuzzy_match(query_for_fuzzy)

        # Case 4A: Score meets threshold AND margin over second best meets policy
        if best_canon and best_score >= self.similarity_threshold:
            margin = best_score - second_score
            if margin >= self.ambiguity_margin:
                # Unambiguous high-confidence match
                info = self._canonical_catalog[best_canon]
                return replace(
                    candidate,
                    canonical_name=info["canonical_name"],
                    display_name=info["display_name"],
                    pubchem_cid=info["pubchem_cid"],
                    atc_codes=list(info["atc_codes"]),
                    resolution_status=ResolutionStatus.RESOLVED,
                    resolution_confidence=round(best_score, 3),
                    requires_review=False,
                    review_reason=None,
                    possible_matches=[]
                )
            else:
                # Ambiguous match: multiple candidates compete within the ambiguity margin
                matches_summary = [f"{c} (similarity: {s:.2f})" for c, s in close_matches]
                return replace(
                    candidate,
                    canonical_name=None,
                    display_name=None,
                    pubchem_cid=None,
                    atc_codes=[],
                    resolution_status=ResolutionStatus.AMBIGUOUS,
                    resolution_confidence=round(best_score, 3),
                    requires_review=True,
                    review_reason=(
                        f"Ambiguous match: candidate '{raw_name}' is close to multiple drugs "
                        f"(best: '{best_canon}' [{best_score:.2f}], second: [{second_score:.2f}], "
                        f"margin: {margin:.2f} < required {self.ambiguity_margin:.2f})."
                    ),
                    possible_matches=matches_summary
                )

        # Case 4B: Low similarity or completely unknown drug
        return replace(
            candidate,
            canonical_name=None,
            display_name=None,
            pubchem_cid=None,
            atc_codes=[],
            resolution_status=ResolutionStatus.UNRESOLVED,
            resolution_confidence=0.0,
            requires_review=True,
            review_reason=(
                f"Unresolved drug: candidate '{raw_name}' does not meet minimum authoritative "
                f"similarity threshold ({self.similarity_threshold:.2f})."
            ),
            possible_matches=[]
        )

    def resolve_candidates(self, candidates: List[MedicationCandidate]) -> List[MedicationCandidate]:
        """Resolve a list of MedicationCandidate entities sequentially."""
        return [self.resolve_candidate(cand) for cand in candidates]

    def resolve_extraction_result(self, result: ExtractionResult) -> ExtractionResult:
        """
        Resolve all medication candidates inside an ExtractionResult and update overall status.
        """
        resolved_cands = self.resolve_candidates(result.medication_candidates)
        
        # Check overall processing status
        all_resolved = len(resolved_cands) > 0 and all(
            c.resolution_status == ResolutionStatus.RESOLVED for c in resolved_cands
        )
        any_resolved = any(
            c.resolution_status == ResolutionStatus.RESOLVED for c in resolved_cands
        )
        
        if all_resolved:
            new_status = ProcessingStatus.SUCCESS
        elif any_resolved:
            new_status = ProcessingStatus.PARTIAL_SUCCESS
        else:
            new_status = ProcessingStatus.PARTIAL_SUCCESS if len(resolved_cands) > 0 else result.overall_status

        return replace(
            result,
            medication_candidates=resolved_cands,
            overall_status=new_status
        )

    def filter_phase4_eligible(
        self,
        candidates: List[MedicationCandidate]
    ) -> Tuple[List[str], bool, List[MedicationCandidate]]:
        """
        Phase 4 Handoff Gate contract.
        
        Evaluates whether a medication list is eligible for automatic downstream Phase 4 analysis:
        - Only candidates with resolution_status == RESOLVED are returned as eligible.
        - is_all_resolved is True ONLY if every candidate is RESOLVED and candidates list is non-empty.
        - Any AMBIGUOUS, UNRESOLVED, or INVALID candidate halts automatic whole-regimen clearance.
        
        Returns:
            (eligible_canonical_names, is_all_resolved, blocked_candidates)
        """
        if not candidates:
            return [], False, []

        eligible: List[str] = []
        blocked: List[MedicationCandidate] = []

        for cand in candidates:
            if cand.resolution_status == ResolutionStatus.RESOLVED and cand.canonical_name:
                eligible.append(cand.canonical_name)
            else:
                blocked.append(cand)

        is_all_resolved = len(eligible) > 0 and len(blocked) == 0
        return eligible, is_all_resolved, blocked
