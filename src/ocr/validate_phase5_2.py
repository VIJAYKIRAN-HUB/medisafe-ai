#!/usr/bin/env python3
"""
MediSafe AI — Phase 5.2 Modular OCR Engine Formal Gate Validation Suite
Script: src/ocr/validate_phase5_2.py

Validates all Phase 5.2 requirements:
- Gate 1: Dependencies installed (easyocr, PyMuPDF).
- Gate 2: EasyOCR initializes successfully on CPU (gpu=False).
- Gate 3: PyMuPDF imports successfully.
- Gate 4: Synthetic typed prescription image generated.
- Gate 5: OCR extraction completes on CPU.
- Gate 6: Every returned item conforms to OCRSegment schema.
- Gate 7: Confidence values are within [0.0, 1.0].
- Gate 8: Bounding boxes are valid geometric polygons.
- Gate 9: Invalid/corrupted files fail safely.
- Gate 10: Missing files fail safely with FileNotFoundError.
- Gate 11: Blank image handled safely without hallucination.
- Gate 12: Phase 5.1 schemas remain compatible.
- Gate 13: Phase 4 SafetyEngine remains untouched.
"""

import sys
import unittest
from pathlib import Path

# Add project root to sys.path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from src.ocr.schemas import BoundingBox, OCRSegment, PrescriptionInput, InputType
from src.ocr.engine import OCREngine, SUPPORTED_IMAGE_EXTENSIONS
from src.ocr.test_engine import TestOCREngine, setup_synthetic_test_assets
from src.ocr.test_schemas import TestPhase51Schemas
from src.safety.safety_engine import SafetyEngine, ENGINE_VERSION


def run_phase5_2_validation():
    print("=" * 80)
    print("MEDISAFE AI — PHASE 5.2: MODULAR OCR ENGINE FORMAL GATE")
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
    # Gate 1: Dependencies Installed
    # =========================================================================
    print("\n--- Gate 1: Dependency Verification ---")
    easyocr_ok = False
    fitz_ok = False
    try:
        import easyocr
        easyocr_ok = True
        easyocr_version = getattr(easyocr, "__version__", "unknown")
    except ImportError as e:
        easyocr_version = f"FAILED: {e}"

    try:
        import fitz
        fitz_ok = True
        fitz_version = getattr(fitz, "__version__", "unknown")
    except ImportError as e:
        fitz_version = f"FAILED: {e}"

    assert_gate(easyocr_ok, f"EasyOCR installed and importable (Version: {easyocr_version})")
    assert_gate(fitz_ok, f"PyMuPDF (fitz) installed and importable (Version: {fitz_version})")

    if not easyocr_ok or not fitz_ok:
        print("\nCRITICAL: Required dependencies not found. Please install via: pip install easyocr PyMuPDF")
        return 1

    # =========================================================================
    # Gate 2: EasyOCR Initializes on CPU
    # =========================================================================
    print("\n--- Gate 2: CPU Configuration & Engine Initialization ---")
    engine = OCREngine(gpu=False)
    assert_gate(engine.gpu is False, "OCREngine strictly configured for CPU execution (gpu=False)")
    assert_gate(engine.reader is not None, "EasyOCR Reader initialized successfully")

    # =========================================================================
    # Gate 3: PyMuPDF Verification
    # =========================================================================
    print("\n--- Gate 3: PyMuPDF Functionality Verification ---")
    doc = fitz.open()  # in-memory empty document
    assert_gate(doc is not None and doc.page_count == 0, "PyMuPDF document engine operational")
    doc.close()

    # =========================================================================
    # Gate 4: Synthetic Image Generation
    # =========================================================================
    print("\n--- Gate 4: Test Assets Generation ---")
    rx_img, blank_img, fake_img, empty_img, txt_file = setup_synthetic_test_assets()
    assert_gate(rx_img.exists() and rx_img.stat().st_size > 0, f"Synthetic prescription image created: {rx_img.name}")
    assert_gate(blank_img.exists() and blank_img.stat().st_size > 0, f"Blank image created: {blank_img.name}")

    # =========================================================================
    # Gate 5: OCR Extraction Completes
    # =========================================================================
    print("\n--- Gate 5: OCR Inference Execution ---")
    segments = engine.extract_image(rx_img, page_number=1)
    assert_gate(len(segments) > 0, f"OCR extraction completed on CPU (Detected {len(segments)} text segments)")

    # =========================================================================
    # Gate 6: Output Conforms to OCRSegment Schema
    # =========================================================================
    print("\n--- Gate 6: Schema Conformance ---")
    all_segments_valid = all(isinstance(s, OCRSegment) for s in segments)
    assert_gate(all_segments_valid, "All extracted items strictly conform to OCRSegment contract")

    # =========================================================================
    # Gate 7: Confidence Bounds [0.0, 1.0]
    # =========================================================================
    print("\n--- Gate 7: Confidence Preservation & Range ---")
    all_conf_valid = all(0.0 <= s.ocr_confidence <= 1.0 for s in segments)
    avg_conf = sum(s.ocr_confidence for s in segments) / len(segments) if segments else 0.0
    assert_gate(all_conf_valid, f"All confidence scores within [0.0, 1.0] (Mean confidence: {avg_conf:.4f})")

    # =========================================================================
    # Gate 8: Bounding Boxes Valid
    # =========================================================================
    print("\n--- Gate 8: Bounding Box Geometric Integrity ---")
    bboxes = [s.bbox for s in segments if s.bbox is not None]
    all_bboxes_valid = all(
        isinstance(b, BoundingBox) and b.x_min <= b.x_max and b.y_min <= b.y_max
        for b in bboxes
    )
    assert_gate(
        len(bboxes) > 0 and all_bboxes_valid,
        f"Spatial bounding boxes valid ({len(bboxes)} bounding boxes verified)"
    )

    # =========================================================================
    # Gate 9: Invalid & Corrupted Files Fail Safely
    # =========================================================================
    print("\n--- Gate 9: Corrupted & Invalid File Safety ---")
    corrupt_safe = False
    try:
        engine.extract_image(fake_img)
    except ValueError:
        corrupt_safe = True
    assert_gate(corrupt_safe, "Corrupted image file rejected with ValueError")

    empty_safe = False
    try:
        engine.extract_image(empty_img)
    except ValueError:
        empty_safe = True
    assert_gate(empty_safe, "Zero-byte file rejected with ValueError")

    unsupported_safe = False
    try:
        engine.extract_image(txt_file)
    except ValueError:
        unsupported_safe = True
    assert_gate(unsupported_safe, "Unsupported file extension rejected with ValueError")

    # =========================================================================
    # Gate 10: Missing Files Fail Safely
    # =========================================================================
    print("\n--- Gate 10: Missing File Safety ---")
    missing_safe = False
    try:
        engine.extract_image("non_existent_file_xyz_123.png")
    except FileNotFoundError:
        missing_safe = True
    assert_gate(missing_safe, "Non-existent file raises FileNotFoundError")

    # =========================================================================
    # Gate 11: Blank Image Handled Safely
    # =========================================================================
    print("\n--- Gate 11: Blank Image Behavior ---")
    blank_segments = engine.extract_image(blank_img, page_number=1)
    assert_gate(
        isinstance(blank_segments, list) and len(blank_segments) == 0,
        "Blank image returns empty segment list without hallucination or error"
    )

    # =========================================================================
    # Gate 12: Phase 5.1 Schema Compatibility & Unit Tests
    # =========================================================================
    print("\n--- Gate 12: Unit Test Suite Execution ---")
    suite = unittest.TestSuite()
    suite.addTests(unittest.TestLoader().loadTestsFromTestCase(TestOCREngine))
    suite.addTests(unittest.TestLoader().loadTestsFromTestCase(TestPhase51Schemas))
    runner = unittest.TextTestRunner(verbosity=1)
    test_result = runner.run(suite)
    assert_gate(
        test_result.wasSuccessful(),
        f"All OCR engine and schema unit tests passed (Ran: {test_result.testsRun})"
    )
    assert_gate(len(test_result.failures) == 0, "Zero test failures")
    assert_gate(len(test_result.errors) == 0, "Zero test errors")

    # =========================================================================
    # Gate 13: Phase 4 Immutability Check
    # =========================================================================
    print("\n--- Gate 13: Phase 4 SafetyEngine Immutability Check ---")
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

    # =========================================================================
    # Final Result
    # =========================================================================
    final_pass = (len(critical_errors) == 0)

    print("\n" + "=" * 80)
    print(f"PHASE 5.2 GATE RESULT: {'PASS' if final_pass else 'FAIL'}")
    print(f"Total Passed Assertions: {assertions_passed}")
    print(f"Critical Errors:         {len(critical_errors)}")
    print(f"Warnings:                {len(warnings)}")
    print("=" * 80)

    return 0 if final_pass else 1


if __name__ == "__main__":
    sys.exit(run_phase5_2_validation())
