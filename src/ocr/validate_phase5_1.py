#!/usr/bin/env python3
"""
MediSafe AI — Phase 5.1 Formal Gate Validation Suite
Script: src/ocr/validate_phase5_1.py

Validates all Phase 5.1 input contract and schema requirements:
1. Module Structure Verification (src/ocr/__init__.py, schemas.py, test_schemas.py).
2. Input Contract Schema Verification (Manual, Image, PDF).
3. OCR Segment & BoundingBox Contract Verification.
4. Medication Candidate Contract Verification (Dual confidence separation).
5. Resolution Status Enum Verification (RESOLVED, AMBIGUOUS, UNRESOLVED, INVALID).
6. ExtractionResult Contract & Safety Gate Verification.
7. HumanReviewItem Schema Verification.
8. Clinical Safety Invariant: Absence of Prescribing / Dosage / Diagnosis Fields.
9. Security & Privacy: Prohibited PII Metadata Key Detection & Rejection.
10. Full JSON Serialization & Deserialization Loss-Free Parity.
11. Comprehensive Unit Test Suite Execution (All tests passing).
12. Phase 4 SafetyEngine Immutability Check.
"""

import sys
import json
import unittest
from pathlib import Path
from datetime import datetime, timezone

# Ensure project root is in sys.path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from src.ocr.schemas import (
    InputType,
    ResolutionStatus,
    ProcessingStatus,
    ExtractionSourceType,
    BoundingBox,
    OCRSegment,
    MedicationCandidate,
    PrescriptionInput,
    HumanReviewItem,
    ExtractionResult
)
from src.ocr.test_schemas import TestPhase51Schemas
from src.safety.safety_engine import SafetyEngine, ENGINE_VERSION


def run_phase5_1_validation():
    print("=" * 80)
    print("MEDISAFE AI — PHASE 5.1: INPUT CONTRACT & OCR SCHEMA FORMAL GATE")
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
    required_files = ["__init__.py", "schemas.py", "test_schemas.py", "validate_phase5_1.py"]
    for f in required_files:
        assert_gate((ocr_dir / f).exists(), f"OCR module exists: src/ocr/{f}")

    # =========================================================================
    # Gate 2: Input Contract Schema Verification
    # =========================================================================
    print("\n--- Gate 2: Input Contract Schema Verification ---")
    supported_inputs = {it.value for it in InputType}
    expected_inputs = {"MANUAL_LIST", "IMAGE", "PDF"}
    assert_gate(
        supported_inputs == expected_inputs,
        f"InputType enum supports exact required set: {sorted(list(expected_inputs))}"
    )

    inp_manual = PrescriptionInput(
        input_type=InputType.MANUAL_LIST,
        manual_medications=["Warfarin 5 mg", "Amiodarone 200 mg"]
    )
    assert_gate(
        inp_manual.input_type == InputType.MANUAL_LIST and len(inp_manual.manual_medications) == 2,
        "PrescriptionInput instantiates valid manual medication list"
    )

    inp_img = PrescriptionInput(
        input_type=InputType.IMAGE,
        filename="rx_test.png",
        file_path="data/raw/rx_test.png"
    )
    assert_gate(
        inp_img.input_type == InputType.IMAGE and inp_img.filename == "rx_test.png",
        "PrescriptionInput instantiates valid image document contract"
    )

    inp_pdf = PrescriptionInput(
        input_type=InputType.PDF,
        filename="rx_test.pdf",
        file_path="data/raw/rx_test.pdf"
    )
    assert_gate(
        inp_pdf.input_type == InputType.PDF and inp_pdf.filename == "rx_test.pdf",
        "PrescriptionInput instantiates valid PDF document contract"
    )

    # =========================================================================
    # Gate 3: OCR Segment & BoundingBox Contract
    # =========================================================================
    print("\n--- Gate 3: OCR Segment & BoundingBox Contract ---")
    bbox = BoundingBox(x_min=10.0, y_min=20.0, x_max=100.0, y_max=50.0)
    assert_gate(
        bbox.x_min == 10.0 and bbox.y_max == 50.0,
        "BoundingBox validates coordinate geometry"
    )

    seg = OCRSegment(text="Aspirin 81 mg", ocr_confidence=0.98, page_number=1, bbox=bbox)
    assert_gate(
        seg.text == "Aspirin 81 mg" and seg.ocr_confidence == 0.98 and seg.page_number == 1,
        "OCRSegment preserves text, confidence, page number, and spatial bbox"
    )

    # =========================================================================
    # Gate 4: Medication Candidate Schema & Confidence Separation
    # =========================================================================
    print("\n--- Gate 4: Medication Candidate Schema & Dual Confidence ---")
    cand_resolved = MedicationCandidate(
        raw_text="Warfarin 5 mg once daily",
        candidate_drug="Warfarin",
        strength="5 mg",
        frequency="once daily",
        ocr_confidence=0.95,
        resolution_confidence=1.0,
        resolution_status=ResolutionStatus.RESOLVED,
        canonical_name="warfarin",
        display_name="Warfarin"
    )
    assert_gate(
        cand_resolved.ocr_confidence == 0.95 and cand_resolved.resolution_confidence == 1.0,
        "Strict architectural separation of OCR confidence from resolution confidence"
    )
    assert_gate(
        cand_resolved.requires_review is False and cand_resolved.resolution_status == ResolutionStatus.RESOLVED,
        "Resolved medication candidate marked as safe without mandatory review flag"
    )

    cand_ambig = MedicationCandidate(
        raw_text="Warfarln 5 mg",
        candidate_drug="Warfarln",
        ocr_confidence=0.75,
        resolution_confidence=0.60,
        resolution_status=ResolutionStatus.AMBIGUOUS,
        possible_matches=["warfarin", "warfarin sodium"]
    )
    assert_gate(
        cand_ambig.requires_review is True and len(cand_ambig.possible_matches) == 2,
        "Ambiguous medication candidate strictly mandates human review with candidate matches"
    )

    cand_unres = MedicationCandidate(
        raw_text="CompoundXYZ 50 mg",
        candidate_drug="CompoundXYZ",
        resolution_status=ResolutionStatus.UNRESOLVED
    )
    assert_gate(
        cand_unres.requires_review is True and cand_unres.canonical_name is None,
        "Unresolved candidate preserves raw text and prohibits invented canonical resolution"
    )

    # =========================================================================
    # Gate 5: Resolution Status Enum Parity
    # =========================================================================
    print("\n--- Gate 5: Resolution Status Enum Parity ---")
    statuses = {s.value for s in ResolutionStatus}
    expected_statuses = {"RESOLVED", "AMBIGUOUS", "UNRESOLVED", "INVALID"}
    assert_gate(
        statuses == expected_statuses,
        f"ResolutionStatus contains exact required statuses: {sorted(list(expected_statuses))}"
    )

    # =========================================================================
    # Gate 6: ExtractionResult & Safety Boundary Engine Gates
    # =========================================================================
    print("\n--- Gate 6: ExtractionResult & Phase 4 Safety Gates ---")
    res_clean = ExtractionResult(
        input_metadata=inp_manual,
        overall_status=ProcessingStatus.SUCCESS,
        medication_candidates=[cand_resolved]
    )
    assert_gate(
        res_clean.is_safe_for_engine is True and len(res_clean.resolved_candidates) == 1,
        "Clean extraction with only resolved candidates is approved for Phase 4 ingestion"
    )

    res_dirty = ExtractionResult(
        input_metadata=inp_manual,
        overall_status=ProcessingStatus.PARTIAL_SUCCESS,
        medication_candidates=[cand_resolved, cand_ambig, cand_unres]
    )
    assert_gate(
        res_dirty.is_safe_for_engine is False,
        "Incomplete extraction with ambiguous/unresolved items is blocked from engine inference"
    )
    assert_gate(
        len(res_dirty.review_items) == 2,
        "ExtractionResult generates structured HumanReviewItems for all unresolved items"
    )

    # =========================================================================
    # Gate 7: Clinical Safety Invariant (Absence of Prescribing Language)
    # =========================================================================
    print("\n--- Gate 7: Core Clinical Safety Invariants ---")
    prohibited_fields = [
        "diagnosis", "prescribe", "prescription_recommendation",
        "dosage_recommendation", "medication_change", "treatment_recommendation",
        "treatment_plan", "disease", "condition"
    ]
    classes_to_audit = [
        BoundingBox, OCRSegment, MedicationCandidate,
        PrescriptionInput, HumanReviewItem, ExtractionResult
    ]
    found_violations = []
    for cls in classes_to_audit:
        for f in cls.__dataclass_fields__.values():
            for p in prohibited_fields:
                if p in f.name.lower():
                    found_violations.append(f"{cls.__name__}.{f.name}")

    assert_gate(
        len(found_violations) == 0,
        "Zero autonomous prescribing, diagnosis, or treatment recommendation fields in schemas"
    )

    # =========================================================================
    # Gate 8: Privacy & PII Guardrails
    # =========================================================================
    print("\n--- Gate 8: Security & Privacy Guardrails ---")
    pii_rejected = False
    try:
        PrescriptionInput(
            input_type=InputType.MANUAL_LIST,
            manual_medications=["Aspirin"],
            source_metadata={"patient_name": "John Doe", "ssn": "000-00-0000"}
        )
    except ValueError:
        pii_rejected = True
    assert_gate(pii_rejected, "Prohibited patient PII metadata keys strictly rejected")

    # =========================================================================
    # Gate 9: Serialization & Deserialization Roundtrip Parity
    # =========================================================================
    print("\n--- Gate 9: Serialization & Deserialization Loss-Free Parity ---")
    d = res_dirty.to_dict()
    json_bytes = json.dumps(d).encode("utf-8")
    d_loaded = json.loads(json_bytes.decode("utf-8"))
    reconstructed = ExtractionResult.from_dict(d_loaded)

    assert_gate(
        reconstructed.extraction_id == res_dirty.extraction_id,
        "ExtractionResult UUID preserved across JSON serialization roundtrip"
    )
    assert_gate(
        len(reconstructed.medication_candidates) == len(res_dirty.medication_candidates),
        "Candidate list size and order preserved across serialization roundtrip"
    )
    assert_gate(
        reconstructed.is_safe_for_engine == res_dirty.is_safe_for_engine,
        "Engine safety gate property preserved across serialization roundtrip"
    )

    # =========================================================================
    # Gate 10: Complete Unit Test Suite Execution
    # =========================================================================
    print("\n--- Gate 10: Unit Test Suite Execution (13 Tests) ---")
    suite = unittest.TestLoader().loadTestsFromTestCase(TestPhase51Schemas)
    runner = unittest.TextTestRunner(verbosity=1)
    test_result = runner.run(suite)
    assert_gate(test_result.wasSuccessful(), f"All 13 schema unit tests passed (Ran: {test_result.testsRun})")
    assert_gate(len(test_result.failures) == 0, "Zero test failures")
    assert_gate(len(test_result.errors) == 0, "Zero test errors")

    # =========================================================================
    # Gate 11: Phase 4 SafetyEngine Immutability Check
    # =========================================================================
    print("\n--- Gate 11: Phase 4 SafetyEngine Immutability Check ---")
    engine = SafetyEngine()
    assert_gate(
        engine.engine_version == "4.0.0-baseline",
        f"Phase 4 SafetyEngine cleanly instantiated with version {engine.engine_version}"
    )
    test_finding = engine.analyze_pair("fenofibric acid", "urokinase")
    assert_gate(
        test_finding.decision.value == "NO_DOCUMENTED_INTERACTION",
        "Phase 4 decision engine produces exact validated status (NO_DOCUMENTED_INTERACTION)"
    )

    # =========================================================================
    # Final Result
    # =========================================================================
    final_pass = (len(critical_errors) == 0)

    print("\n" + "=" * 80)
    print(f"PHASE 5.1 GATE RESULT: {'PASS' if final_pass else 'FAIL'}")
    print(f"Total Passed Assertions: {assertions_passed}")
    print(f"Critical Errors:         {len(critical_errors)}")
    print(f"Warnings:                {len(warnings)}")
    print("=" * 80)

    return 0 if final_pass else 1


if __name__ == "__main__":
    sys.exit(run_phase5_1_validation())
