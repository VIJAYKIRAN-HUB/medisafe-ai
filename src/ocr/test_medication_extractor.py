"""
MediSafe AI — Phase 5.3 Medication Candidate Extractor Unit Tests
Script: src/ocr/test_medication_extractor.py

Tests:
1. "Warfarin 5 mg" extraction.
2. "Amiodarone 200 mg once daily" extraction.
3. "Atorvastatin 20 mg" extraction.
4. "Metformin 500 mg twice daily" extraction.
5. "5 mg once daily" (missing drug name -> candidate_drug=None).
6. "Warfarln 5 mg" (conservative typo preservation -> candidate_drug="Warfarln").
7. Medication with no strength (strength=None).
8. Medication with no frequency (frequency=None).
9. Multiple medication lines extraction.
10. Non-medication header/clinic/doctor text filtering.
11. Unrelated numeric/phone text filtering.
12. Empty OCR segment handling.
13. OCR confidence preservation.
14. Multi-line spatial grouping with bounding box merging.
15. Spatially separated segments separation.
16. Safety invariant verification (zero normalization, zero clinical claims).
"""

import sys
import unittest
from pathlib import Path

# Add project root to sys.path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from src.ocr.schemas import BoundingBox, OCRSegment, MedicationCandidate, ResolutionStatus
from src.ocr.medication_extractor import (
    MedicationExtractor,
    parse_medication_line,
    is_non_medication_text,
    can_group_segments
)


class TestMedicationExtractor(unittest.TestCase):
    """Unit tests for Phase 5.3 Medication Candidate Extractor."""

    def setUp(self):
        self.extractor = MedicationExtractor(enable_spatial_grouping=True)

    def test_01_simple_medication_extraction(self):
        """Test 1: Simple drug + strength extraction ('Warfarin 5 mg')."""
        seg = OCRSegment(
            text="Warfarin 5 mg",
            ocr_confidence=0.98,
            page_number=1,
            bbox=BoundingBox(10, 10, 100, 30)
        )
        candidates = self.extractor.extract_candidates([seg])
        self.assertEqual(len(candidates), 1)
        c = candidates[0]
        self.assertEqual(c.candidate_drug, "Warfarin")
        self.assertEqual(c.strength, "5 mg")
        self.assertIsNone(c.frequency)
        self.assertEqual(c.ocr_confidence, 0.98)
        self.assertEqual(c.resolution_status, ResolutionStatus.UNRESOLVED)
        self.assertTrue(c.requires_review)

    def test_02_full_medication_line_extraction(self):
        """Test 2: Full line extraction ('Amiodarone 200 mg once daily')."""
        seg = OCRSegment(
            text="Amiodarone 200 mg once daily",
            ocr_confidence=0.95,
            page_number=1,
            bbox=BoundingBox(10, 10, 200, 30)
        )
        candidates = self.extractor.extract_candidates([seg])
        self.assertEqual(len(candidates), 1)
        c = candidates[0]
        self.assertEqual(c.candidate_drug, "Amiodarone")
        self.assertEqual(c.strength, "200 mg")
        self.assertEqual(c.frequency, "once daily")
        self.assertEqual(c.source_page, 1)

    def test_03_atorvastatin_extraction(self):
        """Test 3: 'Atorvastatin 20 mg' extraction."""
        seg = OCRSegment(
            text="Atorvastatin 20 mg",
            ocr_confidence=0.94,
            page_number=1,
            bbox=BoundingBox(10, 40, 150, 60)
        )
        candidates = self.extractor.extract_candidates([seg])
        self.assertEqual(len(candidates), 1)
        c = candidates[0]
        self.assertEqual(c.candidate_drug, "Atorvastatin")
        self.assertEqual(c.strength, "20 mg")
        self.assertIsNone(c.frequency)

    def test_04_metformin_extraction(self):
        """Test 4: 'Metformin 500 mg twice daily' extraction."""
        seg = OCRSegment(
            text="Metformin 500 mg twice daily",
            ocr_confidence=0.97,
            page_number=1,
            bbox=BoundingBox(10, 70, 220, 90)
        )
        candidates = self.extractor.extract_candidates([seg])
        self.assertEqual(len(candidates), 1)
        c = candidates[0]
        self.assertEqual(c.candidate_drug, "Metformin")
        self.assertEqual(c.strength, "500 mg")
        self.assertEqual(c.frequency, "twice daily")

    def test_05_missing_drug_name_handling(self):
        """Test 5: '5 mg once daily' lacks drug name -> candidate_drug=None, requires_review=True."""
        seg = OCRSegment(
            text="5 mg once daily",
            ocr_confidence=0.91,
            page_number=1,
            bbox=BoundingBox(10, 10, 120, 30)
        )
        candidates = self.extractor.extract_candidates([seg])
        self.assertEqual(len(candidates), 1)
        c = candidates[0]
        self.assertIsNone(c.candidate_drug)
        self.assertEqual(c.strength, "5 mg")
        self.assertEqual(c.frequency, "once daily")
        self.assertTrue(c.requires_review)
        self.assertIn("No candidate medication name found", c.review_reason)

    def test_06_conservative_typo_handling(self):
        """Test 6: 'Warfarln 5 mg' retains exact OCR typo 'Warfarln' without silent correction."""
        seg = OCRSegment(
            text="Warfarln 5 mg",
            ocr_confidence=0.78,
            page_number=1,
            bbox=BoundingBox(10, 10, 110, 30)
        )
        candidates = self.extractor.extract_candidates([seg])
        self.assertEqual(len(candidates), 1)
        c = candidates[0]
        self.assertEqual(c.candidate_drug, "Warfarln")
        self.assertNotEqual(c.candidate_drug, "Warfarin")  # Zero normalization in Phase 5.3!
        self.assertIsNone(c.canonical_name)
        self.assertEqual(c.resolution_status, ResolutionStatus.UNRESOLVED)
        self.assertTrue(c.requires_review)

    def test_07_medication_with_no_strength(self):
        """Test 7: Medication with no strength sets strength=None."""
        seg = OCRSegment(
            text="Aspirin once daily",
            ocr_confidence=0.92,
            page_number=1,
            bbox=BoundingBox(10, 10, 130, 30)
        )
        candidates = self.extractor.extract_candidates([seg])
        self.assertEqual(len(candidates), 1)
        c = candidates[0]
        self.assertEqual(c.candidate_drug, "Aspirin")
        self.assertIsNone(c.strength)
        self.assertEqual(c.frequency, "once daily")

    def test_08_medication_with_no_frequency(self):
        """Test 8: Medication with no frequency sets frequency=None."""
        seg = OCRSegment(
            text="Lisinopril 10 mg",
            ocr_confidence=0.95,
            page_number=1,
            bbox=BoundingBox(10, 10, 120, 30)
        )
        candidates = self.extractor.extract_candidates([seg])
        self.assertEqual(len(candidates), 1)
        c = candidates[0]
        self.assertEqual(c.candidate_drug, "Lisinopril")
        self.assertEqual(c.strength, "10 mg")
        self.assertIsNone(c.frequency)

    def test_09_multiple_medications_extraction(self):
        """Test 9: Multiple medication lines extract into distinct candidates."""
        segs = [
            OCRSegment("Warfarin 5 mg", 0.98, 1, BoundingBox(10, 50, 120, 70)),
            OCRSegment("Amiodarone 200 mg", 0.96, 1, BoundingBox(10, 100, 160, 120)),
            OCRSegment("Atorvastatin 20 mg", 0.95, 1, BoundingBox(10, 150, 150, 170))
        ]
        candidates = self.extractor.extract_candidates(segs)
        self.assertEqual(len(candidates), 3)
        drugs = [c.candidate_drug for c in candidates]
        self.assertEqual(drugs, ["Warfarin", "Amiodarone", "Atorvastatin"])

    def test_10_non_medication_header_filtering(self):
        """Test 10: Non-medication header/clinic/doctor text is filtered out."""
        segs = [
            OCRSegment("Rx Prescription Order", 0.99, 1, BoundingBox(10, 10, 150, 25)),
            OCRSegment("City General Hospital Medical Center", 0.97, 1, BoundingBox(10, 30, 250, 45)),
            OCRSegment("Dr. Robert Smith, MD", 0.96, 1, BoundingBox(10, 50, 180, 65)),
            OCRSegment("Warfarin 5 mg", 0.95, 1, BoundingBox(10, 90, 120, 110))
        ]
        candidates = self.extractor.extract_candidates(segs)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].candidate_drug, "Warfarin")

    def test_11_unrelated_numeric_and_phone_text(self):
        """Test 11: Unrelated numeric/phone text is filtered out."""
        segs = [
            OCRSegment("Phone: 555-0199 Fax: 555-0198", 0.95, 1, BoundingBox(10, 20, 200, 35)),
            OCRSegment("12345 67890", 0.93, 1, BoundingBox(10, 40, 100, 55)),
            OCRSegment("Amiodarone 200 mg", 0.94, 1, BoundingBox(10, 80, 150, 100))
        ]
        candidates = self.extractor.extract_candidates(segs)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].candidate_drug, "Amiodarone")

    def test_12_empty_ocr_segment_handling(self):
        """Test 12: Empty OCR segments are safely ignored."""
        segs = [
            OCRSegment("", 0.0, 1),
            OCRSegment("   ", 0.5, 1),
            OCRSegment("Warfarin 5 mg", 0.98, 1, BoundingBox(10, 10, 100, 30))
        ]
        candidates = self.extractor.extract_candidates(segs)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].candidate_drug, "Warfarin")

    def test_13_low_confidence_segment_preservation(self):
        """Test 13: Low-confidence OCR segments preserve original confidence score."""
        seg = OCRSegment(
            text="Metformin 500 mg",
            ocr_confidence=0.42,
            page_number=1,
            bbox=BoundingBox(10, 10, 150, 30)
        )
        candidates = self.extractor.extract_candidates([seg])
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].ocr_confidence, 0.42)
        self.assertTrue(candidates[0].requires_review)

    def test_14_multi_line_spatial_grouping(self):
        """Test 14: Multi-segment prescription on same line is grouped into single candidate."""
        segs = [
            OCRSegment("Warfarin", 0.96, 1, BoundingBox(40, 50, 110, 70)),
            OCRSegment("5 mg", 0.94, 1, BoundingBox(120, 50, 160, 70)),
            OCRSegment("once daily", 0.92, 1, BoundingBox(170, 50, 250, 70))
        ]
        candidates = self.extractor.extract_candidates(segs)
        self.assertEqual(len(candidates), 1)
        c = candidates[0]
        self.assertEqual(c.candidate_drug, "Warfarin")
        self.assertEqual(c.strength, "5 mg")
        self.assertEqual(c.frequency, "once daily")
        self.assertEqual(c.raw_text, "Warfarin 5 mg once daily")
        self.assertIsNotNone(c.source_bbox)
        self.assertEqual(c.source_bbox.x_min, 40)
        self.assertEqual(c.source_bbox.x_max, 250)

    def test_15_spatially_separated_segments(self):
        """Test 15: Spatially distant segments are NOT grouped together."""
        segs = [
            OCRSegment("Warfarin 5 mg", 0.98, 1, BoundingBox(40, 50, 180, 70)),
            OCRSegment("Atorvastatin 20 mg", 0.95, 1, BoundingBox(40, 250, 220, 270))
        ]
        candidates = self.extractor.extract_candidates(segs)
        self.assertEqual(len(candidates), 2)
        self.assertEqual(candidates[0].candidate_drug, "Warfarin")
        self.assertEqual(candidates[1].candidate_drug, "Atorvastatin")

    def test_16_safety_invariants(self):
        """Test 16: Verify zero clinical inference, zero normalization, and UNRESOLVED status."""
        seg = OCRSegment("Warfarin 5 mg", 0.98, 1)
        candidates = self.extractor.extract_candidates([seg])
        self.assertEqual(len(candidates), 1)
        c = candidates[0]
        self.assertIsNone(c.canonical_name)
        self.assertIsNone(c.display_name)
        self.assertIsNone(c.resolution_confidence)
        self.assertEqual(c.resolution_status, ResolutionStatus.UNRESOLVED)
        self.assertTrue(c.requires_review)


if __name__ == "__main__":
    unittest.main(verbosity=2)
