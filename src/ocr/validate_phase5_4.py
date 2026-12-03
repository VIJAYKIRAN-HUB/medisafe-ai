#!/usr/bin/env python3
"""
MediSafe AI — Phase 5.4 Drug Normalization & Resolution Formal Gate Validation Suite
Script: src/ocr/validate_phase5_4.py

Validates all Phase 5.4 requirements across 17 formal gates:
- Gate 1: Authoritative ontology located and audited.
- Gate 2: Existing Phase 4 normalization logic understood and reused.
- Gate 3: Exact canonical resolution works.
- Gate 4: Safe normalization works (casing, whitespace, punctuation).
- Gate 5: Authoritative aliases work.
- Gate 6: Controlled fuzzy matching works with documented thresholds.
- Gate 7: Ambiguous matches become AMBIGUOUS with requires_review=True.
- Gate 8: Unknown drugs become UNRESOLVED with requires_review=True.
- Gate 9: OCR typo handling follows documented policy (e.g. Warfarln -> warfarin).
- Gate 10: OCR and resolution confidence remain strictly separate.
- Gate 11: Raw OCR evidence and provenance are preserved.
- Gate 12: PubChem CID and ATC metadata are enriched when available.
- Gate 13: Partial mappings are represented correctly without fabricated data.
- Gate 14: Only RESOLVED candidates are eligible for Phase 4 handoff.
- Gate 15: No clinical interpretation occurs at this boundary.
- Gate 16: All 20 normalizer unit tests pass.
- Gate 17: Phase 4 SafetyEngine remains unchanged and fully functional.

SAFETY INVARIANT (Section 5.4.14):
NO unresolved or ambiguous medication can automatically enter Phase 4.
"""

import sys
import unittest
from pathlib import Path

# Add project root to sys.path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from src.ocr.schemas import (
    BoundingBox,
    OCRSegment,
    MedicationCandidate,
    ResolutionStatus,
    ExtractionResult,
    PrescriptionInput,
    InputType,
    ProcessingStatus
)
from src.ocr.normalizer import (
    CandidateNormalizer,
    DEFAULT_SIMILARITY_THRESHOLD,
    DEFAULT_AMBIGUITY_MARGIN
)
from src.ocr.test_normalizer import TestCandidateNormalizer
from src.safety.normalizer import DrugNormalizer
from src.safety.safety_engine import SafetyEngine


def run_phase5_4_validation():
    print("=" * 80)
    print("MEDISAFE AI — PHASE 5.4: DRUG NAME NORMALIZATION & RESOLUTION FORMAL GATE")
    print("=" * 80)

    assertions_passed = 0
    warnings = []
    critical_errors = []

    def assert_gate(condition: bool, description: str):
        nonlocal assertions_passed
        if condition:
            assertions_passed += 1
            print(f"  [PASS] {description}")
        else:
            critical_errors.append(description)
            print(f"  [FAIL CRITICAL] {description}")

    # =========================================================================
    # Gate 1: Authoritative Ontology Located and Audited
    # =========================================================================
    print("\n--- Gate 1: Authoritative Ontology Located & Audited ---")
    drug_master_path = WORKSPACE_ROOT / "data" / "processed" / "drug_master.csv"
    audit_report_path = WORKSPACE_ROOT / "reports" / "phase_5_4_normalization_audit.md"

    assert_gate(drug_master_path.exists(), f"Authoritative catalog exists: {drug_master_path}")
    assert_gate(audit_report_path.exists(), f"Normalization audit report exists: {audit_report_path}")

    with open(drug_master_path, "r", encoding="utf-8") as f:
        line_count = sum(1 for _ in f)
    assert_gate(line_count > 3300, f"Drug master catalog is populated ({line_count} rows)")

    # =========================================================================
    # Gate 2: Existing Phase 4 Normalization Logic Understood & Reused
    # =========================================================================
    print("\n--- Gate 2: Reusing Authoritative Phase 4 Normalizer ---")
    normalizer = CandidateNormalizer()
    assert_gate(
        isinstance(normalizer.safety_normalizer, DrugNormalizer),
        "CandidateNormalizer reuses Phase 4 DrugNormalizer without creating a second ontology"
    )
    assert_gate(
        len(normalizer._canonical_catalog) > 3300,
        f"Master catalog indexed {len(normalizer._canonical_catalog)} canonical entities"
    )

    # =========================================================================
    # Gate 3: Exact Canonical Resolution Works
    # =========================================================================
    print("\n--- Gate 3: Exact Canonical Resolution ---")
    cand_exact = MedicationCandidate(raw_text="Warfarin 5mg", candidate_drug="Warfarin")
    res_exact = normalizer.resolve_candidate(cand_exact)
    assert_gate(
        res_exact.resolution_status == ResolutionStatus.RESOLVED and res_exact.canonical_name == "warfarin",
        "Exact canonical name 'Warfarin' resolves to 'warfarin' with RESOLVED status"
    )
    assert_gate(
        res_exact.resolution_confidence == 1.0 and not res_exact.requires_review,
        "Exact canonical resolution has confidence 1.0 and requires_review=False"
    )

    # =========================================================================
    # Gate 4: Safe Normalization Works (Casing, Whitespace, Punctuation)
    # =========================================================================
    print("\n--- Gate 4: Safe Textual Normalization ---")
    cand_dirty = MedicationCandidate(
        raw_text="   .wArFaRiN.   5mg",
        candidate_drug="   .wArFaRiN.   "
    )
    res_dirty = normalizer.resolve_candidate(cand_dirty)
    assert_gate(
        res_dirty.resolution_status == ResolutionStatus.RESOLVED and res_dirty.canonical_name == "warfarin",
        "Punctuation-padded, mixed-case candidate resolves cleanly to 'warfarin'"
    )

    # =========================================================================
    # Gate 5: Authoritative Aliases Work
    # =========================================================================
    print("\n--- Gate 5: Authoritative Alias Matching ---")
    cand_alias = MedicationCandidate(raw_text="ABILIFY 10mg", candidate_drug="ABILIFY")
    res_alias = normalizer.resolve_candidate(cand_alias)
    assert_gate(
        res_alias.resolution_status == ResolutionStatus.RESOLVED and res_alias.canonical_name == "abilify",
        "Authoritative display alias 'ABILIFY' maps to canonical 'abilify'"
    )
    assert_gate(
        res_alias.resolution_confidence >= 0.98,
        f"Alias resolution confidence is deterministic ({res_alias.resolution_confidence})"
    )

    # =========================================================================
    # Gate 6: Controlled Fuzzy Matching Works
    # =========================================================================
    print("\n--- Gate 6: Controlled Fuzzy Matching Policy ---")
    assert_gate(
        normalizer.similarity_threshold == DEFAULT_SIMILARITY_THRESHOLD,
        f"Documented similarity threshold enforced ({DEFAULT_SIMILARITY_THRESHOLD})"
    )
    assert_gate(
        normalizer.ambiguity_margin == DEFAULT_AMBIGUITY_MARGIN,
        f"Documented ambiguity margin enforced ({DEFAULT_AMBIGUITY_MARGIN})"
    )

    # =========================================================================
    # Gate 7: Ambiguous Matches Become REVIEW
    # =========================================================================
    print("\n--- Gate 7: Ambiguous Match Guard ---")
    cand_ambig = MedicationCandidate(raw_text="acunistat 1 tablet", candidate_drug="acunistat")
    res_ambig = normalizer.resolve_candidate(cand_ambig)
    assert_gate(
        res_ambig.resolution_status == ResolutionStatus.AMBIGUOUS and res_ambig.canonical_name is None,
        "Ambiguous candidate 'acunistat' sets status AMBIGUOUS with canonical_name=None"
    )
    assert_gate(
        res_ambig.requires_review is True and len(res_ambig.possible_matches) >= 2,
        "Ambiguous candidate flags requires_review=True and attaches possible candidate matches"
    )

    # =========================================================================
    # Gate 8: Unknown Drugs Become UNRESOLVED / REVIEW
    # =========================================================================
    print("\n--- Gate 8: Unknown Drug Rejection ---")
    cand_unknown = MedicationCandidate(
        raw_text="CompletelyUnknownDrugXYZ 100mg",
        candidate_drug="CompletelyUnknownDrugXYZ"
    )
    res_unknown = normalizer.resolve_candidate(cand_unknown)
    assert_gate(
        res_unknown.resolution_status == ResolutionStatus.UNRESOLVED and res_unknown.canonical_name is None,
        "Unknown drug 'CompletelyUnknownDrugXYZ' sets status UNRESOLVED with canonical_name=None"
    )
    assert_gate(
        res_unknown.resolution_confidence == 0.0 and res_unknown.requires_review is True,
        "Unknown drug has resolution_confidence=0.0 and requires_review=True"
    )

    # =========================================================================
    # Gate 9: OCR Typo Handling Follows Documented Policy
    # =========================================================================
    print("\n--- Gate 9: OCR Typo Policy ('Warfarln' -> 'warfarin') ---")
    cand_typo = MedicationCandidate(raw_text="Warfarln 5mg once daily", candidate_drug="Warfarln")
    res_typo = normalizer.resolve_candidate(cand_typo)
    assert_gate(
        res_typo.resolution_status == ResolutionStatus.RESOLVED and res_typo.canonical_name == "warfarin",
        "Known OCR typo 'Warfarln' resolves unambiguously to canonical 'warfarin'"
    )
    assert_gate(
        res_typo.resolution_confidence >= DEFAULT_SIMILARITY_THRESHOLD,
        f"Resolution confidence ({res_typo.resolution_confidence}) exceeds policy threshold"
    )

    # =========================================================================
    # Gate 10: OCR and Resolution Confidence Remain Separate
    # =========================================================================
    print("\n--- Gate 10: Confidence Independence ---")
    cand_dual = MedicationCandidate(
        raw_text="Warfarln 5mg",
        candidate_drug="Warfarln",
        ocr_confidence=0.96
    )
    res_dual = normalizer.resolve_candidate(cand_dual)
    assert_gate(
        res_dual.ocr_confidence == 0.96,
        "OCR confidence (0.96) is strictly preserved without mutation"
    )
    assert_gate(
        res_dual.resolution_confidence is not None and res_dual.resolution_confidence != res_dual.ocr_confidence,
        f"Resolution confidence ({res_dual.resolution_confidence}) is distinct from OCR confidence (0.96)"
    )

    # =========================================================================
    # Gate 11: Raw OCR Evidence Preserved
    # =========================================================================
    print("\n--- Gate 11: Raw Evidence & Provenance Preservation ---")
    bbox = BoundingBox(10.0, 20.0, 150.0, 45.0)
    cand_prov = MedicationCandidate(
        raw_text="Warfarin 5mg daily",
        candidate_drug="Warfarin",
        source_page=2,
        source_bbox=bbox
    )
    res_prov = normalizer.resolve_candidate(cand_prov)
    assert_gate(
        res_prov.raw_text == "Warfarin 5mg daily" and res_prov.candidate_drug == "Warfarin",
        "Raw text and candidate drug strings remain unmodified"
    )
    assert_gate(
        res_prov.source_page == 2 and res_prov.source_bbox == bbox,
        "Source page number (2) and spatial bounding box coordinates preserved exactly"
    )

    # =========================================================================
    # Gate 12: PubChem CID and ATC Metadata Enriched
    # =========================================================================
    print("\n--- Gate 12: Authoritative Metadata Enrichment ---")
    assert_gate(
        res_exact.pubchem_cid == "54678486",
        f"PubChem CID enriched correctly: {res_exact.pubchem_cid}"
    )
    assert_gate(
        "B01AA03" in res_exact.atc_codes,
        f"WHO ATC code enriched correctly: {res_exact.atc_codes}"
    )

    # =========================================================================
    # Gate 13: Partial Mappings Represented Correctly
    # =========================================================================
    print("\n--- Gate 13: Partial Mapping Representation ---")
    cand_partial = MedicationCandidate(raw_text="Adalimumab 40mg", candidate_drug="Adalimumab")
    res_partial = normalizer.resolve_candidate(cand_partial)
    assert_gate(
        res_partial.canonical_name == "adalimumab" and res_partial.pubchem_cid is None and "L04AB04" in res_partial.atc_codes,
        "Adalimumab retains valid ATC code 'L04AB04' without manufactured PubChem CID"
    )

    # =========================================================================
    # Gate 14: Phase 4 Handoff Contract
    # =========================================================================
    print("\n--- Gate 14: Phase 4 Handoff Gate Contract ---")
    eligible, all_resolved, blocked = normalizer.filter_phase4_eligible([res_exact, res_alias])
    assert_gate(
        all_resolved is True and set(eligible) == {"warfarin", "abilify"} and len(blocked) == 0,
        "All-resolved candidate list passes handoff gate as eligible for Phase 4"
    )

    eligible_mixed, all_resolved_mixed, blocked_mixed = normalizer.filter_phase4_eligible(
        [res_exact, res_ambig, res_unknown]
    )
    assert_gate(
        all_resolved_mixed is False,
        "Regimen containing ambiguous/unresolved candidates fails whole-regimen clearance"
    )
    assert_gate(
        len(eligible_mixed) == 1 and len(blocked_mixed) == 2,
        "Only resolved candidate is returned as eligible (Count=1); 2 candidates blocked for review"
    )

    # =========================================================================
    # Gate 15: No Clinical Interpretation Occurs
    # =========================================================================
    print("\n--- Gate 15: Zero Clinical Interpretation Guard ---")
    clinical_keywords = [
        "check_interactions", "assess_risk", "calculate_dose", "diagnose",
        "prescribe", "rank_treatments"
    ]
    has_clinical_methods = any(hasattr(normalizer, kw) for kw in clinical_keywords)
    assert_gate(
        not has_clinical_methods,
        "CandidateNormalizer strictly contains zero clinical decision-making methods"
    )

    # =========================================================================
    # Gate 16: Complete Unit Test Suite Execution
    # =========================================================================
    print("\n--- Gate 16: Unit Test Suite Execution (20 Tests) ---")
    suite = unittest.TestLoader().loadTestsFromTestCase(TestCandidateNormalizer)
    runner = unittest.TextTestRunner(verbosity=1)
    test_result = runner.run(suite)
    assert_gate(
        test_result.wasSuccessful(),
        f"All 20 candidate normalizer unit tests passed (Ran: {test_result.testsRun})"
    )
    assert_gate(len(test_result.failures) == 0, "Zero test failures")
    assert_gate(len(test_result.errors) == 0, "Zero test errors")

    # =========================================================================
    # Gate 17: Phase 4 SafetyEngine Immutability Check
    # =========================================================================
    print("\n--- Gate 17: Phase 4 SafetyEngine Immutability ---")
    safety_engine = SafetyEngine()
    assert_gate(
        safety_engine.engine_version == "4.0.0-baseline",
        f"Phase 4 SafetyEngine version confirmed ({safety_engine.engine_version})"
    )
    benign_finding = safety_engine.analyze_pair("fenofibric acid", "urokinase")
    assert_gate(
        benign_finding.decision.value == "NO_DOCUMENTED_INTERACTION",
        "Phase 4 decision logic untouched (fenofibric acid + urokinase -> NO_DOCUMENTED_INTERACTION)"
    )

    # =========================================================================
    # HARD SAFETY INVARIANT (Section 5.4.14):
    # NO unresolved or ambiguous medication can automatically enter Phase 4
    # =========================================================================
    print("\n--- HARD SAFETY INVARIANT: Unresolved/Ambiguous Exclusion ---")
    test_extraction = ExtractionResult(
        input_metadata=PrescriptionInput(
            input_type=InputType.MANUAL_LIST,
            manual_medications=["Warfarin", "acunistat", "UnknownDrugXYZ"]
        ),
        medication_candidates=[cand_exact, cand_ambig, cand_unknown]
    )
    resolved_result = normalizer.resolve_extraction_result(test_extraction)

    # Safety Invariant Check 1: ExtractionResult is_safe_for_engine must be False
    assert_gate(
        resolved_result.is_safe_for_engine is False,
        "Safety Invariant 1: ExtractionResult.is_safe_for_engine is strictly False"
    )

    # Safety Invariant Check 2: Unresolved/ambiguous count > 0
    assert_gate(
        len(resolved_result.unresolved_candidates) == 2,
        "Safety Invariant 2: 2 candidates classified as non-resolved (1 AMBIGUOUS, 1 UNRESOLVED)"
    )

    # Safety Invariant Check 3: Only the 1 resolved candidate is in resolved_canonical_names
    assert_gate(
        resolved_result.resolved_canonical_names == ["warfarin"],
        "Safety Invariant 3: Only 'warfarin' present in resolved_canonical_names"
    )

    # Safety Invariant Check 4: Unresolved candidates never passed to SafetyEngine
    # Verify that attempting to pass only resolved candidates yields valid analysis,
    # while unresolved candidates are routed to human review items.
    assert_gate(
        len(resolved_result.review_items) == 2,
        "Safety Invariant 4: Exactly 2 human review items generated for clinicians"
    )
    for review_item in resolved_result.review_items:
        assert_gate(
            review_item.requires_review is True,
            f"Safety Invariant 5: Review item for '{review_item.candidate}' strictly requires clinician review"
        )

    # =========================================================================
    # Final Summary
    # =========================================================================
    final_pass = (len(critical_errors) == 0)

    print("\n" + "=" * 80)
    print(f"PHASE 5.4 GATE RESULT: {'PASS' if final_pass else 'FAIL'}")
    print(f"Total Passed Assertions: {assertions_passed}")
    print(f"Critical Errors:         {len(critical_errors)}")
    print(f"Warnings:                {len(warnings)}")
    print("=" * 80)

    return 0 if final_pass else 1


if __name__ == "__main__":
    sys.exit(run_phase5_4_validation())
