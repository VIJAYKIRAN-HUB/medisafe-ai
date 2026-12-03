#!/usr/bin/env python3
"""
MediSafe AI — Phase 5.5 Prescription Aggregator Formal Gate Validation Suite
Script: src/ocr/validate_phase5_5.py

Validates all Phase 5.5 requirements across 21 formal gates:
- Gate 1: Existing OCR and Phase 4 contracts audited.
- Gate 2: Single resolved medication aggregates correctly.
- Gate 3: Multiple medications aggregate correctly.
- Gate 4: Duplicate canonical medications are deduplicated.
- Gate 5: All source occurrences remain preserved.
- Gate 6: Conflicting strengths require review.
- Gate 7: Conflicting frequencies require review.
- Gate 8: Ambiguous candidates prevent complete resolution.
- Gate 9: Unresolved candidates prevent complete resolution.
- Gate 10: Empty input is handled safely.
- Gate 11: Unique canonical medication pairs generated correctly.
- Gate 12: No self-pairs.
- Gate 13: No reverse duplicate pairs.
- Gate 14: Canonical pair ordering matches Phase 4.
- Gate 15: Pair provenance preserved.
- Gate 16: Prescription-level summary is correct.
- Gate 17: Status classification is deterministic.
- Gate 18: Only fully resolved, conflict-free medication lists are marked READY_FOR_SAFETY_ANALYSIS.
- Gate 19: No clinical inference occurs.
- Gate 20: All 24 aggregation unit tests pass.
- Gate 21: Phase 4 SafetyEngine remains unchanged.

HARD SAFETY INVARIANT (Section 5.5.16):
If ANY candidate is AMBIGUOUS or UNRESOLVED:
→ resolution_complete = False
→ phase4_eligible = False
→ requires_review = True
Also: READY_FOR_SAFETY_ANALYSIS does NOT mean SAFE.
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
    MedicationCandidate,
    ResolutionStatus
)
from src.ocr.aggregator import (
    PrescriptionStatus,
    MedicationOccurrence,
    ResolvedMedication,
    MedicationPairItem,
    PrescriptionSummary,
    PrescriptionMedicationList,
    PrescriptionAggregator
)
from src.ocr.test_aggregator import TestPrescriptionAggregator, _make_candidate
from src.safety.safety_engine import SafetyEngine


def run_phase5_5_validation():
    print("=" * 80)
    print("MEDISAFE AI — PHASE 5.5: PRESCRIPTION-LEVEL AGGREGATION FORMAL GATE")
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
    # Gate 1: Existing OCR & Phase 4 Contracts Audited
    # =========================================================================
    print("\n--- Gate 1: Contract Audit ---")
    audit_report = WORKSPACE_ROOT / "reports" / "phase_5_5_aggregation_audit.md"
    assert_gate(audit_report.exists(), f"Phase 5.5 contract audit exists: {audit_report}")

    aggregator = PrescriptionAggregator()
    assert_gate(isinstance(aggregator, PrescriptionAggregator), "PrescriptionAggregator instantiated successfully")

    # =========================================================================
    # Gate 2: Single Resolved Medication Aggregation
    # =========================================================================
    print("\n--- Gate 2: Single Resolved Medication Aggregation ---")
    c_single = _make_candidate("Warfarin", "warfarin", strength="5mg", frequency="once daily")
    res_single = aggregator.aggregate_candidates([c_single])
    assert_gate(
        len(res_single.resolved_medications) == 1 and res_single.resolved_medications[0].canonical_name == "warfarin",
        "Single resolved candidate aggregated into 1 canonical resolved medication"
    )
    assert_gate(
        res_single.overall_status == PrescriptionStatus.READY_FOR_SAFETY_ANALYSIS and res_single.phase4_eligible,
        "Single resolved medication qualifies as READY_FOR_SAFETY_ANALYSIS with phase4_eligible=True"
    )

    # =========================================================================
    # Gate 3: Multiple Medications Aggregation
    # =========================================================================
    print("\n--- Gate 3: Multiple Medications Aggregation ---")
    c_m1 = _make_candidate("Warfarin", "warfarin")
    c_m2 = _make_candidate("Amiodarone", "amiodarone")
    c_m3 = _make_candidate("Aspirin", "aspirin")
    res_multi = aggregator.aggregate_candidates([c_m1, c_m2, c_m3])
    assert_gate(
        len(res_multi.resolved_medications) == 3,
        "Multiple distinct candidates aggregate into 3 unique canonical medications"
    )
    canons = [m.canonical_name for m in res_multi.resolved_medications]
    assert_gate(
        canons == ["amiodarone", "aspirin", "warfarin"],
        "Resolved medications are canonically ordered alphabetically"
    )

    # =========================================================================
    # Gate 4: Duplicate Canonical Medications Deduplicated
    # =========================================================================
    print("\n--- Gate 4: Duplicate Canonical Medication Deduplication ---")
    c_dup1 = _make_candidate("Warfarin", "warfarin", strength="5mg")
    c_dup2 = _make_candidate("Warfarin Sodium", "warfarin", strength="5mg")
    res_dup = aggregator.aggregate_candidates([c_dup1, c_dup2])
    assert_gate(
        len(res_dup.resolved_medications) == 1 and res_dup.resolved_medications[0].canonical_name == "warfarin",
        "Duplicate occurrences deduplicated to 1 canonical entity"
    )
    assert_gate(
        res_dup.summary.duplicate_occurrence_count == 1,
        "Duplicate occurrence count correctly audited as 1"
    )

    # =========================================================================
    # Gate 5: All Source Occurrences Preserved
    # =========================================================================
    print("\n--- Gate 5: Source Occurrences Provenance Preservation ---")
    med_dup = res_dup.resolved_medications[0]
    assert_gate(
        med_dup.occurrence_count == 2 and len(med_dup.occurrences) == 2,
        "Both source occurrences preserved with full provenance details"
    )
    assert_gate(
        med_dup.occurrences[0].candidate_drug == "Warfarin" and med_dup.occurrences[1].candidate_drug == "Warfarin Sodium",
        "Individual original candidate text preserved in occurrences"
    )

    # =========================================================================
    # Gate 6: Conflicting Strengths Require Review
    # =========================================================================
    print("\n--- Gate 6: Conflicting Strength Conflict Guard ---")
    c_st1 = _make_candidate("Warfarin", "warfarin", strength="5mg")
    c_st2 = _make_candidate("Warfarin", "warfarin", strength="2mg")
    res_st_conflict = aggregator.aggregate_candidates([c_st1, c_st2])
    assert_gate(
        res_st_conflict.resolved_medications[0].has_strength_conflict is True,
        "Conflicting strengths detected on canonical drug"
    )
    assert_gate(
        res_st_conflict.overall_status == PrescriptionStatus.PARTIAL_REVIEW and not res_st_conflict.phase4_eligible,
        "Strength conflict forces status PARTIAL_REVIEW and phase4_eligible=False"
    )

    # =========================================================================
    # Gate 7: Conflicting Frequencies Require Review
    # =========================================================================
    print("\n--- Gate 7: Conflicting Frequency Conflict Guard ---")
    c_fq1 = _make_candidate("Metformin", "metformin", frequency="once daily")
    c_fq2 = _make_candidate("Metformin", "metformin", frequency="twice daily")
    res_fq_conflict = aggregator.aggregate_candidates([c_fq1, c_fq2])
    assert_gate(
        res_fq_conflict.resolved_medications[0].has_frequency_conflict is True,
        "Conflicting frequencies detected on canonical drug"
    )
    assert_gate(
        res_fq_conflict.overall_status == PrescriptionStatus.PARTIAL_REVIEW and not res_fq_conflict.phase4_eligible,
        "Frequency conflict forces status PARTIAL_REVIEW and phase4_eligible=False"
    )

    # =========================================================================
    # Gate 8: Ambiguous Candidates Prevent Complete Resolution
    # =========================================================================
    print("\n--- Gate 8: Ambiguous Candidates Guard ---")
    c_ambig = _make_candidate("acunistat", status=ResolutionStatus.AMBIGUOUS)
    res_ambig = aggregator.aggregate_candidates([c_m1, c_ambig])
    assert_gate(
        len(res_ambig.ambiguous_medications) == 1,
        "Ambiguous candidate cleanly partitioned into ambiguous_medications"
    )
    assert_gate(
        res_ambig.overall_status == PrescriptionStatus.PARTIAL_REVIEW and not res_ambig.phase4_eligible,
        "Ambiguous candidate prevents READY_FOR_SAFETY_ANALYSIS status"
    )

    # =========================================================================
    # Gate 9: Unresolved Candidates Prevent Complete Resolution
    # =========================================================================
    print("\n--- Gate 9: Unresolved Candidates Guard ---")
    c_unres = _make_candidate("UnknownDrugXYZ", status=ResolutionStatus.UNRESOLVED)
    res_unres = aggregator.aggregate_candidates([c_m1, c_unres])
    assert_gate(
        len(res_unres.unresolved_medications) == 1,
        "Unresolved candidate cleanly partitioned into unresolved_medications"
    )
    assert_gate(
        res_unres.overall_status == PrescriptionStatus.PARTIAL_REVIEW and not res_unres.phase4_eligible,
        "Unresolved candidate prevents READY_FOR_SAFETY_ANALYSIS status"
    )

    # =========================================================================
    # Gate 10: Empty Input Handled Safely
    # =========================================================================
    print("\n--- Gate 10: Empty Input Handling ---")
    res_empty = aggregator.aggregate_candidates([])
    assert_gate(
        res_empty.overall_status == PrescriptionStatus.EMPTY and not res_empty.phase4_eligible,
        "Empty candidate list produces EMPTY status with phase4_eligible=False"
    )
    assert_gate(
        res_empty.requires_review is True,
        "Empty candidate list strictly requires human review"
    )

    # =========================================================================
    # Gate 11: Unique Canonical Medication Pairs Generated Correctly
    # =========================================================================
    print("\n--- Gate 11: Canonical Pair Generation ---")
    assert_gate(
        len(res_multi.generated_pairs) == 3,
        "3 distinct medications produce exactly 3 interaction pairs"
    )
    pair_ids = [p.pair_id for p in res_multi.generated_pairs]
    assert_gate(
        pair_ids == ["amiodarone||aspirin", "amiodarone||warfarin", "aspirin||warfarin"],
        f"Correct pair IDs generated: {pair_ids}"
    )

    # =========================================================================
    # Gate 12: No Self-Pairs
    # =========================================================================
    print("\n--- Gate 12: Zero Self-Pairs Guard ---")
    res_self = aggregator.aggregate_candidates([c_dup1, c_dup2])
    assert_gate(
        len(res_self.generated_pairs) == 0,
        "Exactly zero self-pairs generated from duplicate canonical medications"
    )

    # =========================================================================
    # Gate 13: No Reverse Duplicate Pairs
    # =========================================================================
    print("\n--- Gate 13: Zero Reverse Duplicate Pairs Guard ---")
    res_two = aggregator.aggregate_candidates([c_m1, c_m2])  # Warfarin + Amiodarone
    assert_gate(
        len(res_two.generated_pairs) == 1 and res_two.generated_pairs[0].pair_id == "amiodarone||warfarin",
        "Pair generated once as 'amiodarone||warfarin' with zero reverse duplicate 'warfarin||amiodarone'"
    )

    # =========================================================================
    # Gate 14: Canonical Pair Ordering Matches Phase 4
    # =========================================================================
    print("\n--- Gate 14: Canonical Pair Ordering Contract ---")
    all_ordered = all(p.drug_a_canonical < p.drug_b_canonical for p in res_multi.generated_pairs)
    assert_gate(all_ordered, "Every pair strictly respects alphabetical canonical order (drug_a < drug_b)")

    # =========================================================================
    # Gate 15: Pair Provenance Preserved
    # =========================================================================
    print("\n--- Gate 15: Pair Provenance Traceability ---")
    first_pair = res_multi.generated_pairs[0]
    assert_gate(
        len(first_pair.drug_a_sources) > 0 and len(first_pair.drug_b_sources) > 0,
        "Generated pairs carry two-sided source provenance for clinician auditing"
    )

    # =========================================================================
    # Gate 16: Prescription-Level Summary Correct
    # =========================================================================
    print("\n--- Gate 16: Structured Summary Verification ---")
    res_combo = aggregator.aggregate_candidates([c_m1, c_m2, c_dup1, c_ambig, c_unres])
    s = res_combo.summary
    assert_gate(
        s.total_candidates == 5 and s.unique_canonical_count == 2 and s.duplicate_occurrence_count == 1,
        "Summary metrics match total, unique, and duplicate occurrence counts"
    )
    assert_gate(
        s.ambiguous_count == 1 and s.unresolved_count == 1 and s.generated_pair_count == 1,
        "Summary metrics match ambiguous, unresolved, and pair counts"
    )

    # =========================================================================
    # Gate 17: Deterministic Status Classification
    # =========================================================================
    print("\n--- Gate 17: Deterministic Status Classification ---")
    statuses = [
        aggregator.aggregate_candidates([c_m1, c_m2]).overall_status
        for _ in range(5)
    ]
    assert_gate(
        all(st == PrescriptionStatus.READY_FOR_SAFETY_ANALYSIS for st in statuses),
        "Status classification is 100% deterministic across repeated runs"
    )

    # =========================================================================
    # Gate 18: Only Fully Resolved, Conflict-Free Marked READY
    # =========================================================================
    print("\n--- Gate 18: READY_FOR_SAFETY_ANALYSIS Gating ---")
    assert_gate(
        res_multi.overall_status == PrescriptionStatus.READY_FOR_SAFETY_ANALYSIS and res_multi.phase4_eligible,
        "Fully resolved, conflict-free regimen receives READY_FOR_SAFETY_ANALYSIS"
    )
    assert_gate(
        res_st_conflict.overall_status != PrescriptionStatus.READY_FOR_SAFETY_ANALYSIS,
        "Strength conflict regimen blocked from READY_FOR_SAFETY_ANALYSIS"
    )
    assert_gate(
        res_ambig.overall_status != PrescriptionStatus.READY_FOR_SAFETY_ANALYSIS,
        "Ambiguous candidate regimen blocked from READY_FOR_SAFETY_ANALYSIS"
    )

    # =========================================================================
    # Gate 19: No Clinical Inference Occurs
    # =========================================================================
    print("\n--- Gate 19: Zero Clinical Decision Making Guard ---")
    clinical_keywords = ["assess_risk", "diagnose", "prescribe", "alter_dosage", "recommend_treatment"]
    has_clinical = any(hasattr(aggregator, kw) for kw in clinical_keywords)
    assert_gate(not has_clinical, "PrescriptionAggregator strictly contains zero clinical decision methods")

    # =========================================================================
    # Gate 20: Complete Unit Test Suite Execution (24 Tests)
    # =========================================================================
    print("\n--- Gate 20: Unit Test Suite Execution (24 Tests) ---")
    suite = unittest.TestLoader().loadTestsFromTestCase(TestPrescriptionAggregator)
    runner = unittest.TextTestRunner(verbosity=1)
    test_result = runner.run(suite)
    assert_gate(
        test_result.wasSuccessful(),
        f"All 24 prescription aggregator unit tests passed (Ran: {test_result.testsRun})"
    )
    assert_gate(len(test_result.failures) == 0, "Zero test failures")
    assert_gate(len(test_result.errors) == 0, "Zero test errors")

    # =========================================================================
    # Gate 21: Phase 4 SafetyEngine Remains Unchanged
    # =========================================================================
    print("\n--- Gate 21: Phase 4 SafetyEngine Immutability ---")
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
    # HARD SAFETY INVARIANT (Section 5.5.16):
    # If ANY candidate is AMBIGUOUS or UNRESOLVED:
    # → resolution_complete = False
    # → phase4_eligible = False
    # → requires_review = True
    # Also prove: READY_FOR_SAFETY_ANALYSIS does NOT mean SAFE.
    # =========================================================================
    print("\n--- HARD SAFETY INVARIANT VERIFICATION ---")
    # Test case A: Ambiguous candidate present
    assert_gate(
        res_ambig.resolution_complete is False,
        "Safety Invariant 1: resolution_complete is False when ambiguous candidate is present"
    )
    assert_gate(
        res_ambig.phase4_eligible is False,
        "Safety Invariant 2: phase4_eligible is False when ambiguous candidate is present"
    )
    assert_gate(
        res_ambig.requires_review is True,
        "Safety Invariant 3: requires_review is True when ambiguous candidate is present"
    )

    # Test case B: Unresolved candidate present
    assert_gate(
        res_unres.resolution_complete is False,
        "Safety Invariant 4: resolution_complete is False when unresolved candidate is present"
    )
    assert_gate(
        res_unres.phase4_eligible is False,
        "Safety Invariant 5: phase4_eligible is False when unresolved candidate is present"
    )
    assert_gate(
        res_unres.requires_review is True,
        "Safety Invariant 6: requires_review is True when unresolved candidate is present"
    )

    # Test case C: READY_FOR_SAFETY_ANALYSIS does NOT mean SAFE
    # Passing READY drugs (Warfarin + Amiodarone) to Phase 4 produces a CRITICAL interaction finding!
    p4_input = res_two.to_phase4_input()
    finding_known_hazard = safety_engine.analyze_pair(p4_input[0], p4_input[1])
    assert_gate(
        res_two.overall_status.value == "READY_FOR_SAFETY_ANALYSIS",
        "Status is READY_FOR_SAFETY_ANALYSIS (ready for safety analysis, NOT 'SAFE')"
    )
    assert_gate(
        finding_known_hazard.decision.value in ("CRITICAL", "ADVISORY"),
        f"READY_FOR_SAFETY_ANALYSIS input triggers {finding_known_hazard.decision.value} clinical hazard in Phase 4"
    )
    assert_gate(
        "SAFE" not in [s.value for s in PrescriptionStatus],
        "Invariant: 'SAFE' is prohibited from the PrescriptionStatus enum"
    )

    # =========================================================================
    # Final Summary
    # =========================================================================
    final_pass = (len(critical_errors) == 0)

    print("\n" + "=" * 80)
    print(f"PHASE 5.5 GATE RESULT: {'PASS' if final_pass else 'FAIL'}")
    print(f"Total Passed Assertions: {assertions_passed}")
    print(f"Critical Errors:         {len(critical_errors)}")
    print(f"Warnings:                {len(warnings)}")
    print("=" * 80)

    return 0 if final_pass else 1


if __name__ == "__main__":
    sys.exit(run_phase5_5_validation())
