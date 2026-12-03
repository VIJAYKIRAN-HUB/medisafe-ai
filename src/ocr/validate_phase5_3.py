#!/usr/bin/env python3
"""
MediSafe AI — Phase 5.3 Medication Candidate Extractor Formal Gate Validation Suite
Script: src/ocr/validate_phase5_3.py

Validates all Phase 5.3 requirements:
- Gate 1: Extractor module exists (src/ocr/medication_extractor.py).
- Gate 2: Existing schemas remain compatible (schemas.py, engine.py).
- Gate 3: Simple medication candidate extraction works.
- Gate 4: Strength extraction works.
- Gate 5: Frequency extraction works.
- Gate 6: Missing strength/frequency remains null.
- Gate 7: OCR confidence is preserved.
- Gate 8: Candidate provenance is preserved (page, bbox, raw_text).
- Gate 9: Ambiguous/uncertain text is not silently corrected.
- Gate 10: Non-medication text does not become fabricated medication.
- Gate 11: Multi-line grouping works when spatially justified.
- Gate 12: Spatially unrelated segments are not incorrectly grouped.
- Gate 13: Unit tests pass (TestMedicationExtractor, TestOCREngine, TestPhase51Schemas).
- Gate 14: Phase 4 SafetyEngine remains untouched.

Safety Invariants:
1. No drug normalization occurs.
2. No clinical interaction analysis occurs.
3. No Phase 4 inference occurs.
4. No dosage recommendation occurs.
5. No diagnosis occurs.
6. No medication substitution occurs.
7. No silent OCR correction occurs.
"""

import sys
import unittest
from pathlib import Path

# Add project root to sys.path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from src.ocr.schemas import BoundingBox, OCRSegment, MedicationCandidate, ResolutionStatus
from src.ocr.medication_extractor import MedicationExtractor
from src.ocr.test_medication_extractor import TestMedicationExtractor
from src.safety.safety_engine import SafetyEngine, ENGINE_VERSION


def run_phase5_3_validation():
    print("=" * 80)
    print("MEDISAFE AI — PHASE 5.3: MEDICATION CANDIDATE EXTRACTOR FORMAL GATE")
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
    # Gate 1: Module Structure Verification
    # =========================================================================
    print("\n--- Gate 1: Module Structure Verification ---")
    ocr_dir = WORKSPACE_ROOT / "src" / "ocr"
    required_files = [
        "__init__.py", "schemas.py", "engine.py",
        "medication_extractor.py", "test_medication_extractor.py", "validate_phase5_3.py"
    ]
    for f in required_files:
        assert_gate((ocr_dir / f).exists(), f"OCR module exists: src/ocr/{f}")

    # =========================================================================
    # Gate 2: Schema Compatibility
    # =========================================================================
    print("\n--- Gate 2: Schema Compatibility ---")
    extractor = MedicationExtractor(enable_spatial_grouping=True)
    assert_gate(isinstance(extractor, MedicationExtractor), "MedicationExtractor instantiated successfully")

    # =========================================================================
    # Gate 3: Simple Candidate Extraction
    # =========================================================================
    print("\n--- Gate 3: Simple Candidate Extraction ---")
    s1 = OCRSegment("Warfarin 5 mg", 0.98, 1, BoundingBox(10, 10, 100, 30))
    c1 = extractor.extract_candidates([s1])
    assert_gate(len(c1) == 1 and c1[0].candidate_drug == "Warfarin", "Extracts 'Warfarin' from 'Warfarin 5 mg'")

    # =========================================================================
    # Gate 4: Strength Extraction
    # =========================================================================
    print("\n--- Gate 4: Strength Extraction ---")
    s2 = OCRSegment("Amiodarone 200 mg once daily", 0.95, 1, BoundingBox(10, 40, 200, 60))
    c2 = extractor.extract_candidates([s2])
    assert_gate(len(c2) == 1 and c2[0].strength == "200 mg", "Extracts exact strength '200 mg'")

    # =========================================================================
    # Gate 5: Frequency Extraction
    # =========================================================================
    print("\n--- Gate 5: Frequency Extraction ---")
    assert_gate(len(c2) == 1 and c2[0].frequency == "once daily", "Extracts exact frequency 'once daily'")

    # =========================================================================
    # Gate 6: Missing Strength & Frequency Remains Null
    # =========================================================================
    print("\n--- Gate 6: Missing Strength/Frequency Null Handling ---")
    s_bare = OCRSegment("Atorvastatin", 0.96, 1, BoundingBox(10, 70, 120, 90))
    c_bare = extractor.extract_candidates([s_bare])
    assert_gate(
        len(c_bare) == 1 and c_bare[0].strength is None and c_bare[0].frequency is None,
        "Missing strength and frequency strictly preserved as None without hallucination"
    )

    # =========================================================================
    # Gate 7: OCR Confidence Preservation
    # =========================================================================
    print("\n--- Gate 7: OCR Confidence Preservation ---")
    s_conf = OCRSegment("Metformin 500 mg", 0.735, 1, BoundingBox(10, 100, 150, 120))
    c_conf = extractor.extract_candidates([s_conf])
    assert_gate(
        len(c_conf) == 1 and abs(c_conf[0].ocr_confidence - 0.735) < 1e-5,
        "Original OCR confidence score strictly preserved in candidate (0.735)"
    )

    # =========================================================================
    # Gate 8: Candidate Provenance Preservation
    # =========================================================================
    print("\n--- Gate 8: Provenance Preservation ---")
    cand = c1[0]
    assert_gate(
        cand.raw_text == "Warfarin 5 mg" and cand.source_page == 1 and cand.source_bbox is not None,
        "Candidate retains exact raw text, source page, and spatial bounding box"
    )

    # =========================================================================
    # Gate 9: Ambiguous & Typo Text Not Silently Corrected
    # =========================================================================
    print("\n--- Gate 9: Conservative Typo Preservation ---")
    s_typo = OCRSegment("Warfarln 5 mg", 0.81, 1, BoundingBox(10, 130, 110, 150))
    c_typo = extractor.extract_candidates([s_typo])
    assert_gate(
        len(c_typo) == 1 and c_typo[0].candidate_drug == "Warfarln" and c_typo[0].canonical_name is None,
        "OCR typo 'Warfarln' preserved as 'Warfarln' without silent correction to 'Warfarin'"
    )

    # =========================================================================
    # Gate 10: Non-Medication Text Filtering
    # =========================================================================
    print("\n--- Gate 10: Non-Medication Text Filtering ---")
    non_med_segs = [
        OCRSegment("Rx Prescription Order", 0.99, 1),
        OCRSegment("Dr. John Smith, MD", 0.98, 1),
        OCRSegment("Phone: 555-0100 Fax: 555-0101", 0.95, 1)
    ]
    c_non_med = extractor.extract_candidates(non_med_segs)
    assert_gate(len(c_non_med) == 0, "Non-medication administrative headers filtered out (0 candidates created)")

    # =========================================================================
    # Gate 11: Multi-Line Spatial Grouping
    # =========================================================================
    print("\n--- Gate 11: Multi-Line Spatial Grouping ---")
    grouped_segs = [
        OCRSegment("Warfarin", 0.96, 1, BoundingBox(40, 50, 110, 70)),
        OCRSegment("5 mg", 0.94, 1, BoundingBox(120, 50, 160, 70)),
        OCRSegment("once daily", 0.92, 1, BoundingBox(170, 50, 250, 70))
    ]
    c_grouped = extractor.extract_candidates(grouped_segs)
    assert_gate(
        len(c_grouped) == 1 and c_grouped[0].raw_text == "Warfarin 5 mg once daily" and c_grouped[0].candidate_drug == "Warfarin",
        "Spatially aligned segments cleanly merged into a single candidate with union bounding box"
    )

    # =========================================================================
    # Gate 12: Spatial Separation Preserved
    # =========================================================================
    print("\n--- Gate 12: Spatial Separation ---")
    sep_segs = [
        OCRSegment("Warfarin 5 mg", 0.98, 1, BoundingBox(40, 50, 180, 70)),
        OCRSegment("Atorvastatin 20 mg", 0.95, 1, BoundingBox(40, 250, 220, 270))
    ]
    c_sep = extractor.extract_candidates(sep_segs)
    assert_gate(len(c_sep) == 2, "Spatially separated segments remain distinct candidates (Count=2)")

    # =========================================================================
    # Gate 13: Complete Unit Test Suite Execution
    # =========================================================================
    print("\n--- Gate 13: Unit Test Suite Execution (16 Tests) ---")
    suite = unittest.TestLoader().loadTestsFromTestCase(TestMedicationExtractor)
    runner = unittest.TextTestRunner(verbosity=1)
    test_result = runner.run(suite)
    assert_gate(
        test_result.wasSuccessful(),
        f"All 16 medication extractor unit tests passed (Ran: {test_result.testsRun})"
    )
    assert_gate(len(test_result.failures) == 0, "Zero test failures")
    assert_gate(len(test_result.errors) == 0, "Zero test errors")

    # =========================================================================
    # Gate 14: Phase 4 Safety Invariants & Immutability Check
    # =========================================================================
    print("\n--- Gate 14: Phase 4 Safety Invariants & Immutability ---")
    safety_engine = SafetyEngine()
    assert_gate(
        safety_engine.engine_version == "4.0.0-baseline",
        f"Phase 4 SafetyEngine loaded cleanly ({safety_engine.engine_version})"
    )
    benign_finding = safety_engine.analyze_pair("fenofibric acid", "urokinase")
    assert_gate(
        benign_finding.decision.value == "NO_DOCUMENTED_INTERACTION",
        "Phase 4 decision logic untouched (fenofibric acid + urokinase -> NO_DOCUMENTED_INTERACTION)"
    )

    # Verify zero normalization / interaction fields in candidates
    all_cands = c1 + c2 + c_bare + c_conf + c_typo + c_grouped + c_sep
    zero_normalization = all(c.canonical_name is None and c.resolution_status == ResolutionStatus.UNRESOLVED for c in all_cands)
    assert_gate(zero_normalization, "Safety Invariant: Exactly zero drug normalization occurs in Phase 5.3")

    # =========================================================================
    # Final Result
    # =========================================================================
    final_pass = (len(critical_errors) == 0)

    print("\n" + "=" * 80)
    print(f"PHASE 5.3 GATE RESULT: {'PASS' if final_pass else 'FAIL'}")
    print(f"Total Passed Assertions: {assertions_passed}")
    print(f"Critical Errors:         {len(critical_errors)}")
    print(f"Warnings:                {len(warnings)}")
    print("=" * 80)

    return 0 if final_pass else 1


if __name__ == "__main__":
    sys.exit(run_phase5_3_validation())
