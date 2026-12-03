"""
MediSafe AI — Phase 5.1 Input & OCR Schema Unit Tests
Script: src/ocr/test_schemas.py

Executes comprehensive validation of:
1. Valid manual medication input
2. Valid image input
3. Valid PDF input
4. Valid OCR result & BoundingBox
5. Valid resolved medication
6. Ambiguous medication handling
7. Unresolved medication handling
8. Invalid status, coordinate, and confidence values
9. Missing required fields
10. Serialization and deserialization roundtrip (JSON parity)
11. Strict clinical safety boundaries (zero prescribing/diagnosis fields)
12. Security & privacy (PII key detection & rejection)
13. ExtractionResult engine safety gates (is_safe_for_engine invariant)
"""

import sys
import json
import unittest
from pathlib import Path

# Add project root to sys.path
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


class TestPhase51Schemas(unittest.TestCase):
    """Schema-level deterministic unit tests."""

    def test_01_valid_manual_medication_input(self):
        """Test 1: Valid manual medication list input contract."""
        meds = ["Warfarin 5 mg", "Amiodarone 200 mg", "Atorvastatin 20 mg"]
        inp = PrescriptionInput(
            input_type=InputType.MANUAL_LIST,
            manual_medications=meds,
            source_metadata={"entry_method": "clinician_portal"}
        )
        self.assertEqual(inp.input_type, InputType.MANUAL_LIST)
        self.assertEqual(inp.manual_medications, meds)
        self.assertEqual(inp.status, ProcessingStatus.PENDING)
        self.assertTrue(len(inp.input_id) > 10)
        self.assertTrue(len(inp.created_at_utc) > 10)

    def test_02_valid_image_input(self):
        """Test 2: Valid prescription image input contract."""
        inp = PrescriptionInput(
            input_type=InputType.IMAGE,
            filename="rx_sample_01.png",
            file_path="data/raw/prescriptions/rx_sample_01.png",
            file_bytes_sha256="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            source_metadata={"dpi": 300, "mime": "image/png", "file_size_bytes": 1048576}
        )
        self.assertEqual(inp.input_type, InputType.IMAGE)
        self.assertEqual(inp.filename, "rx_sample_01.png")
        self.assertEqual(inp.source_metadata["dpi"], 300)

    def test_03_valid_pdf_input(self):
        """Test 3: Valid prescription PDF input contract."""
        inp = PrescriptionInput(
            input_type=InputType.PDF,
            filename="discharge_order.pdf",
            file_path="data/raw/prescriptions/discharge_order.pdf",
            source_metadata={"page_count": 2, "is_encrypted": False}
        )
        self.assertEqual(inp.input_type, InputType.PDF)
        self.assertEqual(inp.filename, "discharge_order.pdf")
        self.assertEqual(inp.source_metadata["page_count"], 2)

    def test_04_valid_ocr_segment_and_bbox(self):
        """Test 4: Valid OCR segment with spatial BoundingBox."""
        poly = [[10.0, 20.0], [150.0, 20.0], [150.0, 45.0], [10.0, 45.0]]
        bbox = BoundingBox.from_easyocr_polygon(poly)
        self.assertEqual(bbox.x_min, 10.0)
        self.assertEqual(bbox.y_min, 20.0)
        self.assertEqual(bbox.x_max, 150.0)
        self.assertEqual(bbox.y_max, 45.0)
        self.assertEqual(bbox.polygon, poly)

        seg = OCRSegment(
            text="Warfarin 5 mg",
            ocr_confidence=0.965,
            page_number=1,
            bbox=bbox,
            source_info="EasyOCR_cpu"
        )
        self.assertEqual(seg.text, "Warfarin 5 mg")
        self.assertEqual(seg.ocr_confidence, 0.965)
        self.assertEqual(seg.page_number, 1)
        self.assertIsNotNone(seg.bbox)

    def test_05_valid_resolved_medication(self):
        """Test 5: Valid resolved medication candidate (safe for Phase 4)."""
        cand = MedicationCandidate(
            raw_text="Warfarin 5 mg once daily",
            candidate_drug="Warfarin",
            strength="5 mg",
            frequency="once daily",
            source_page=1,
            ocr_confidence=0.95,
            resolution_confidence=1.0,
            resolution_status=ResolutionStatus.RESOLVED,
            canonical_name="warfarin",
            display_name="Warfarin",
            pubchem_cid="54684598",
            atc_codes=["B01AA03"]
        )
        self.assertEqual(cand.resolution_status, ResolutionStatus.RESOLVED)
        self.assertFalse(cand.requires_review)
        self.assertIsNone(cand.review_reason)
        self.assertEqual(cand.canonical_name, "warfarin")

    def test_06_ambiguous_medication(self):
        """Test 6: Ambiguous medication requires human clinical review."""
        cand = MedicationCandidate(
            raw_text="Warfarln 5 mg",
            candidate_drug="Warfarln",
            strength="5 mg",
            ocr_confidence=0.72,
            resolution_confidence=0.65,
            resolution_status=ResolutionStatus.AMBIGUOUS,
            possible_matches=["warfarin", "warfarin sodium"],
            review_reason="Typo suspected: 'Warfarln' matches warfarin (0.85) or warfarin sodium (0.80)."
        )
        self.assertEqual(cand.resolution_status, ResolutionStatus.AMBIGUOUS)
        self.assertTrue(cand.requires_review)
        self.assertIn("Typo suspected", cand.review_reason)
        self.assertEqual(len(cand.possible_matches), 2)

        # Check conversion to HumanReviewItem
        review_item = HumanReviewItem.from_candidate(cand)
        self.assertEqual(review_item.candidate, "Warfarln")
        self.assertEqual(review_item.resolution_status, ResolutionStatus.AMBIGUOUS)
        self.assertTrue(review_item.requires_review)

    def test_07_unresolved_medication(self):
        """Test 7: Unresolved novel drug is flagged for review without silent guessing."""
        cand = MedicationCandidate(
            raw_text="NovelBioCompoundXYZ 100 mg",
            candidate_drug="NovelBioCompoundXYZ",
            strength="100 mg",
            ocr_confidence=0.92,
            resolution_confidence=0.0,
            resolution_status=ResolutionStatus.UNRESOLVED
        )
        self.assertEqual(cand.resolution_status, ResolutionStatus.UNRESOLVED)
        self.assertTrue(cand.requires_review)
        self.assertIsNone(cand.canonical_name)

    def test_08_invalid_status_and_values(self):
        """Test 8: Strict validation rejects invalid coordinates, confidence, or empty strings."""
        # Empty raw_text
        with self.assertRaises(ValueError):
            MedicationCandidate(raw_text="", candidate_drug="Aspirin")
        with self.assertRaises(ValueError):
            MedicationCandidate(raw_text="   ", candidate_drug="Aspirin")

        # Empty candidate_drug
        with self.assertRaises(ValueError):
            MedicationCandidate(raw_text="Aspirin 81 mg", candidate_drug="")

        # Inverted bounding box coordinates
        with self.assertRaises(ValueError):
            BoundingBox(x_min=100.0, y_min=20.0, x_max=50.0, y_max=40.0)

        # Out-of-bounds confidence (< 0 or > 1)
        with self.assertRaises(ValueError):
            OCRSegment(text="Test", ocr_confidence=1.5)
        with self.assertRaises(ValueError):
            OCRSegment(text="Test", ocr_confidence=-0.1)

        # Invalid page number (< 1)
        with self.assertRaises(ValueError):
            OCRSegment(text="Test", page_number=0)

    def test_09_missing_required_fields(self):
        """Test 9: Missing required fields in PrescriptionInput strictly rejected."""
        # MANUAL_LIST without medications
        with self.assertRaises(ValueError):
            PrescriptionInput(input_type=InputType.MANUAL_LIST, manual_medications=None)
        with self.assertRaises(ValueError):
            PrescriptionInput(input_type=InputType.MANUAL_LIST, manual_medications=[])
        with self.assertRaises(ValueError):
            PrescriptionInput(input_type=InputType.MANUAL_LIST, manual_medications=["  ", ""])

        # IMAGE without filename or path
        with self.assertRaises(ValueError):
            PrescriptionInput(input_type=InputType.IMAGE, filename=None, file_path=None)

        # PDF without filename or path
        with self.assertRaises(ValueError):
            PrescriptionInput(input_type=InputType.PDF, filename=None, file_path=None)

    def test_10_serialization_roundtrip(self):
        """Test 10: Complete ExtractionResult serialization and deserialization roundtrip."""
        inp = PrescriptionInput(
            input_type=InputType.MANUAL_LIST,
            manual_medications=["Warfarin 5 mg", "Amiodarone 200 mg"]
        )
        cand1 = MedicationCandidate(
            raw_text="Warfarin 5 mg",
            candidate_drug="Warfarin",
            strength="5 mg",
            ocr_confidence=0.98,
            resolution_confidence=1.0,
            resolution_status=ResolutionStatus.RESOLVED,
            canonical_name="warfarin",
            display_name="Warfarin"
        )
        cand2 = MedicationCandidate(
            raw_text="Amiodarone 200 mg",
            candidate_drug="Amiodarone",
            strength="200 mg",
            ocr_confidence=0.97,
            resolution_confidence=1.0,
            resolution_status=ResolutionStatus.RESOLVED,
            canonical_name="amiodarone hydrochloride",
            display_name="Amiodarone Hydrochloride"
        )
        result = ExtractionResult(
            input_metadata=inp,
            overall_status=ProcessingStatus.SUCCESS,
            extracted_full_text="Warfarin 5 mg\nAmiodarone 200 mg",
            medication_candidates=[cand1, cand2],
            source_type=ExtractionSourceType.MANUAL_ENTRY
        )

        d = result.to_dict()
        # Verify JSON serializability
        json_str = json.dumps(d)
        parsed_json = json.loads(json_str)

        # Reconstruct from dict
        reconstructed = ExtractionResult.from_dict(parsed_json)

        self.assertEqual(result.extraction_id, reconstructed.extraction_id)
        self.assertEqual(result.overall_status, reconstructed.overall_status)
        self.assertEqual(len(result.medication_candidates), len(reconstructed.medication_candidates))
        self.assertEqual(result.resolved_canonical_names, reconstructed.resolved_canonical_names)
        self.assertTrue(reconstructed.is_safe_for_engine)

    def test_11_safety_boundary_prohibited_fields(self):
        """Test 11: Schema boundary check: strictly zero prescribing or diagnosis fields."""
        prohibited_concepts = [
            "diagnosis", "prescribe", "prescription_recommendation",
            "dosage_recommendation", "medication_change", "treatment_recommendation",
            "treatment_plan", "disease", "condition"
        ]

        # Scan dataclass fields of all schema classes
        classes_to_audit = [
            BoundingBox, OCRSegment, MedicationCandidate,
            PrescriptionInput, HumanReviewItem, ExtractionResult
        ]

        for cls in classes_to_audit:
            field_names = [f.name.lower() for f in cls.__dataclass_fields__.values()]
            for f in field_names:
                for prohibited in prohibited_concepts:
                    self.assertNotIn(
                        prohibited, f,
                        f"Safety violation: Schema class '{cls.__name__}' contains prohibited prescribing field '{f}'."
                    )

    def test_12_privacy_pii_rejection(self):
        """Test 12: Security & Privacy: Prohibited patient PII metadata keys are rejected."""
        with self.assertRaises(ValueError):
            PrescriptionInput(
                input_type=InputType.IMAGE,
                filename="test.png",
                source_metadata={"patient_name": "Jane Doe"}
            )
        with self.assertRaises(ValueError):
            PrescriptionInput(
                input_type=InputType.PDF,
                filename="test.pdf",
                source_metadata={"ssn": "000-11-2222"}
            )

    def test_13_extraction_result_safety_gates(self):
        """Test 13: Invariant: is_safe_for_engine is False when unresolved/ambiguous candidates exist."""
        inp = PrescriptionInput(input_type=InputType.MANUAL_LIST, manual_medications=["Test 1", "Test 2"])
        cand_resolved = MedicationCandidate(
            raw_text="Warfarin 5 mg",
            candidate_drug="Warfarin",
            resolution_status=ResolutionStatus.RESOLVED,
            canonical_name="warfarin"
        )
        cand_unresolved = MedicationCandidate(
            raw_text="UnknownDrug 10 mg",
            candidate_drug="UnknownDrug",
            resolution_status=ResolutionStatus.UNRESOLVED
        )

        # Mix of resolved and unresolved
        result_mixed = ExtractionResult(
            input_metadata=inp,
            overall_status=ProcessingStatus.PARTIAL_SUCCESS,
            medication_candidates=[cand_resolved, cand_unresolved]
        )
        self.assertFalse(result_mixed.is_safe_for_engine)
        self.assertEqual(len(result_mixed.resolved_candidates), 1)
        self.assertEqual(len(result_mixed.unresolved_candidates), 1)
        self.assertEqual(len(result_mixed.review_items), 1)

        # Pure resolved
        result_clean = ExtractionResult(
            input_metadata=inp,
            overall_status=ProcessingStatus.SUCCESS,
            medication_candidates=[cand_resolved]
        )
        self.assertTrue(result_clean.is_safe_for_engine)


if __name__ == "__main__":
    unittest.main(verbosity=2)
