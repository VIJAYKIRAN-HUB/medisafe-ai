"""
MediSafe AI — End-to-End Document Ingestion Pipeline Test Suite
Script: src/ocr/test_ingestion.py

Implements 22 comprehensive unit tests for DocumentIngestionPipeline:
1. Manual input pipeline.
2. Image input pipeline (PNG).
3. Text PDF pipeline (digital text layer extraction).
4. Scanned PDF pipeline (rendered page OCR).
5. Multi-page PDF (different medications across pages).
6. Duplicate medications across pages.
7. Page provenance preservation.
8. Unknown medication handling (blocks clearance).
9. Ambiguous medication handling (blocks clearance).
10. Empty / blank image handling.
11. Corrupted image handling.
12. Corrupted PDF handling.
13. Unsupported file extension handling.
14. Partial page processing failure surfacing.
15. READY_FOR_SAFETY_ANALYSIS qualification.
16. Blocked resolution status (PARTIAL_REVIEW / EMPTY).
17. Phase 4 handoff allowed when eligible.
18. Phase 4 handoff blocked (raises ValueError) when unready.
19. Deterministic repeated processing.
20. Serialization and deserialization roundtrip.
21. Zero clinical inference in ingestion layer.
22. Phase 4 SafetyEngine immutability.
"""

import sys
import unittest
import tempfile
import shutil
from pathlib import Path
from PIL import Image, ImageDraw
import pymupdf as fitz

# Add project root to sys.path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from src.ocr.schemas import (
    PrescriptionInput,
    InputType,
    ResolutionStatus
)
from src.ocr.aggregator import PrescriptionStatus
from src.ocr.ingestion import DocumentIngestionPipeline, ingest
from src.safety.safety_engine import SafetyEngine


class TestDocumentIngestionPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = Path(tempfile.mkdtemp(prefix="medisafe_test_ingestion_"))
        cls.pipeline = DocumentIngestionPipeline()

        # 1. Create synthetic typed image
        cls.synthetic_img_path = cls.temp_dir / "synthetic_prescription.png"
        img = Image.new("RGB", (700, 300), color="white")
        draw = ImageDraw.Draw(img)
        draw.text((40, 40), "Warfarin 5 mg once daily", fill="black")
        draw.text((40, 120), "Amiodarone 200 mg once daily", fill="black")
        img.save(cls.synthetic_img_path)

        # 2. Create synthetic digital text PDF (2 pages)
        cls.digital_pdf_path = cls.temp_dir / "digital_prescription.pdf"
        doc = fitz.open()
        p1 = doc.new_page(width=595, height=842)
        p1.insert_text((50, 100), "Warfarin 5 mg once daily", fontsize=14)
        p2 = doc.new_page(width=595, height=842)
        p2.insert_text((50, 100), "Amiodarone 200 mg once daily", fontsize=14)
        doc.save(str(cls.digital_pdf_path))
        doc.close()

        # 3. Create cross-page duplicate PDF
        cls.duplicate_pdf_path = cls.temp_dir / "duplicate_pages.pdf"
        doc_dup = fitz.open()
        p1_dup = doc_dup.new_page(width=595, height=842)
        p1_dup.insert_text((50, 100), "Warfarin 5 mg once daily", fontsize=14)
        p2_dup = doc_dup.new_page(width=595, height=842)
        p2_dup.insert_text((50, 100), "Warfarin 5 mg once daily", fontsize=14)
        doc_dup.save(str(cls.duplicate_pdf_path))
        doc_dup.close()

        # 4. Create synthetic scanned PDF (image embedded without text layer)
        cls.scanned_pdf_path = cls.temp_dir / "scanned_prescription.pdf"
        doc_scanned = fitz.open()
        p_scanned = doc_scanned.new_page(width=595, height=842)
        p_scanned.insert_image(fitz.Rect(50, 50, 450, 250), filename=str(cls.synthetic_img_path))
        doc_scanned.save(str(cls.scanned_pdf_path))
        doc_scanned.close()

        # 5. Blank image
        cls.blank_img_path = cls.temp_dir / "blank.png"
        blank = Image.new("RGB", (300, 300), color="white")
        blank.save(cls.blank_img_path)

        # 6. Corrupted files
        cls.corrupted_img_path = cls.temp_dir / "corrupted.png"
        with open(cls.corrupted_img_path, "wb") as f:
            f.write(b"NOT_A_VALID_IMAGE_HEADER_12345")

        cls.corrupted_pdf_path = cls.temp_dir / "corrupted.pdf"
        with open(cls.corrupted_pdf_path, "wb") as f:
            f.write(b"NOT_A_VALID_PDF_HEADER_12345")

        # 7. Unsupported file
        cls.unsupported_file_path = cls.temp_dir / "document.docx"
        with open(cls.unsupported_file_path, "w") as f:
            f.write("Some document content")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.temp_dir, ignore_errors=True)

    def test_01_manual_input_pipeline(self):
        """Test 1: Manual list input processes through full extractor and normalizer."""
        inp = PrescriptionInput(
            input_type=InputType.MANUAL_LIST,
            manual_medications=["Warfarin 5 mg once daily", "Amiodarone 200 mg once daily"]
        )
        res = self.pipeline.ingest(inp)

        self.assertEqual(res.overall_status, PrescriptionStatus.READY_FOR_SAFETY_ANALYSIS)
        self.assertTrue(res.phase4_eligible)
        self.assertEqual(len(res.resolved_medications), 2)
        self.assertEqual(len(res.generated_pairs), 1)
        self.assertEqual(res.generated_pairs[0].pair_id, "amiodarone||warfarin")
        self.assertEqual(res.source_type, "MANUAL_ENTRY")

    def test_02_image_pipeline(self):
        """Test 2: Image input runs OCR and aggregates detected medications."""
        inp = PrescriptionInput(
            input_type=InputType.IMAGE,
            file_path=str(self.synthetic_img_path)
        )
        res = self.pipeline.ingest(inp)

        self.assertTrue(res.processing_complete)
        self.assertGreaterEqual(len(res.resolved_medications), 1)
        self.assertEqual(res.source_type, "IMAGE_OCR")
        self.assertEqual(res.page_count, 1)

    def test_03_text_pdf_pipeline(self):
        """Test 3: Digital text PDF routes to digital extraction without running OCR."""
        inp = PrescriptionInput(
            input_type=InputType.PDF,
            file_path=str(self.digital_pdf_path)
        )
        res = self.pipeline.ingest(inp)

        self.assertEqual(res.overall_status, PrescriptionStatus.READY_FOR_SAFETY_ANALYSIS)
        self.assertTrue(res.phase4_eligible)
        self.assertEqual(res.source_type, "DIGITAL_PDF_TEXT")
        self.assertEqual(res.page_count, 2)
        canons = [m.canonical_name for m in res.resolved_medications]
        self.assertEqual(set(canons), {"warfarin", "amiodarone"})

    def test_04_scanned_pdf_pipeline(self):
        """Test 4: Scanned PDF lacking text layer routes to page rendering and OCR."""
        inp = PrescriptionInput(
            input_type=InputType.PDF,
            file_path=str(self.scanned_pdf_path)
        )
        res = self.pipeline.ingest(inp)

        self.assertTrue(res.processing_complete)
        self.assertEqual(res.source_type, "SCANNED_PDF_OCR")
        self.assertGreaterEqual(len(res.resolved_medications), 1)

    def test_05_multi_page_pdf(self):
        """Test 5: Multi-page PDF aggregates medications across different pages into pairs."""
        inp = PrescriptionInput(
            input_type=InputType.PDF,
            file_path=str(self.digital_pdf_path)
        )
        res = self.pipeline.ingest(inp)

        self.assertEqual(res.page_count, 2)
        self.assertEqual(len(res.generated_pairs), 1)
        self.assertEqual(res.generated_pairs[0].pair_id, "amiodarone||warfarin")

    def test_06_duplicate_across_pages(self):
        """Test 6: Same medication on multiple pages deduplicates to 1 canonical drug with occurrence_count=2."""
        inp = PrescriptionInput(
            input_type=InputType.PDF,
            file_path=str(self.duplicate_pdf_path)
        )
        res = self.pipeline.ingest(inp)

        self.assertEqual(len(res.resolved_medications), 1)
        med = res.resolved_medications[0]
        self.assertEqual(med.canonical_name, "warfarin")
        self.assertEqual(med.occurrence_count, 2)
        self.assertEqual(len(med.occurrences), 2)
        pages = {occ.source_page for occ in med.occurrences}
        self.assertEqual(pages, {1, 2})

    def test_07_page_provenance(self):
        """Test 7: Extracted medications strictly preserve their originating page numbers."""
        inp = PrescriptionInput(
            input_type=InputType.PDF,
            file_path=str(self.digital_pdf_path)
        )
        res = self.pipeline.ingest(inp)

        warfarin = next(m for m in res.resolved_medications if m.canonical_name == "warfarin")
        amiodarone = next(m for m in res.resolved_medications if m.canonical_name == "amiodarone")
        self.assertEqual(warfarin.occurrences[0].source_page, 1)
        self.assertEqual(amiodarone.occurrences[0].source_page, 2)

    def test_08_unknown_medication(self):
        """Test 8: Prescription containing unknown medication blocks whole-regimen clearance."""
        inp = PrescriptionInput(
            input_type=InputType.MANUAL_LIST,
            manual_medications=["Warfarin 5 mg", "CompletelyUnknownDrugXYZ 100 mg"]
        )
        res = self.pipeline.ingest(inp)

        self.assertEqual(res.overall_status, PrescriptionStatus.PARTIAL_REVIEW)
        self.assertFalse(res.phase4_eligible)
        self.assertFalse(res.resolution_complete)
        self.assertTrue(res.requires_review)
        self.assertEqual(len(res.unresolved_medications), 1)

    def test_09_ambiguous_medication(self):
        """Test 9: Prescription containing ambiguous candidate blocks whole-regimen clearance."""
        inp = PrescriptionInput(
            input_type=InputType.MANUAL_LIST,
            manual_medications=["Warfarin 5 mg", "acunistat 1 tablet"]
        )
        res = self.pipeline.ingest(inp)

        self.assertEqual(res.overall_status, PrescriptionStatus.PARTIAL_REVIEW)
        self.assertFalse(res.phase4_eligible)
        self.assertEqual(len(res.ambiguous_medications), 1)

    def test_10_empty_blank_input(self):
        """Test 10: Blank image safely produces EMPTY status with phase4_eligible=False."""
        inp = PrescriptionInput(
            input_type=InputType.IMAGE,
            file_path=str(self.blank_img_path)
        )
        res = self.pipeline.ingest(inp)

        self.assertEqual(res.overall_status, PrescriptionStatus.EMPTY)
        self.assertFalse(res.phase4_eligible)
        self.assertTrue(res.requires_review)

    def test_11_corrupted_image(self):
        """Test 11: Corrupted image file fails safely with structured error and review required."""
        inp = PrescriptionInput(
            input_type=InputType.IMAGE,
            file_path=str(self.corrupted_img_path)
        )
        res = self.pipeline.ingest(inp)

        self.assertEqual(res.overall_status, PrescriptionStatus.EMPTY)
        self.assertFalse(res.phase4_eligible)
        self.assertFalse(res.processing_complete)
        self.assertTrue(len(res.errors) > 0)

    def test_12_corrupted_pdf(self):
        """Test 12: Corrupted PDF file fails safely with structured error and review required."""
        inp = PrescriptionInput(
            input_type=InputType.PDF,
            file_path=str(self.corrupted_pdf_path)
        )
        res = self.pipeline.ingest(inp)

        self.assertEqual(res.overall_status, PrescriptionStatus.EMPTY)
        self.assertFalse(res.phase4_eligible)
        self.assertFalse(res.processing_complete)
        self.assertTrue(len(res.errors) > 0)

    def test_13_unsupported_file(self):
        """Test 13: Unsupported file extension fails safely with structured error."""
        inp = PrescriptionInput(
            input_type=InputType.IMAGE,
            file_path=str(self.unsupported_file_path)
        )
        res = self.pipeline.ingest(inp)

        self.assertEqual(res.overall_status, PrescriptionStatus.EMPTY)
        self.assertFalse(res.phase4_eligible)
        self.assertFalse(res.processing_complete)
        self.assertIn("Unsupported image extension", res.errors[0])

    def test_14_partial_page_failure(self):
        """Test 14: Failure on a single page of multi-page PDF sets processing_complete=False and review required."""
        # Create a 2-page PDF
        partial_pdf = self.temp_dir / "partial_fail.pdf"
        doc = fitz.open()
        p1 = doc.new_page(width=595, height=842)
        p1.insert_text((50, 100), "Warfarin 5 mg once daily", fontsize=14)
        p2 = doc.new_page(width=595, height=842)
        p2.insert_text((50, 100), "Amiodarone 200 mg once daily", fontsize=14)
        doc.save(str(partial_pdf))
        doc.close()

        # Monkeypatch page 2 to simulate hardware/rendering failure
        original_open = fitz.open
        try:
            def faulty_open(fpath):
                d = original_open(fpath)
                class FaultyDoc:
                    def __init__(self, real_doc):
                        self._d = real_doc
                        self.page_count = real_doc.page_count
                    def __getitem__(self, idx):
                        if idx == 1:
                            raise RuntimeError("Simulated corruption on page 2 rendering")
                        return self._d[idx]
                    def close(self):
                        self._d.close()
                return FaultyDoc(d)

            fitz.open = faulty_open
            inp = PrescriptionInput(input_type=InputType.PDF, file_path=str(partial_pdf))
            res = self.pipeline.ingest(inp)

            self.assertFalse(res.processing_complete)
            self.assertFalse(res.phase4_eligible)
            self.assertEqual(res.overall_status, PrescriptionStatus.PARTIAL_REVIEW)
            self.assertTrue(len(res.errors) >= 1)
            # Page 1 candidate was still extracted safely
            self.assertEqual(len(res.resolved_medications), 1)
            self.assertEqual(res.resolved_medications[0].canonical_name, "warfarin")

        finally:
            fitz.open = original_open

    def test_15_complete_resolution_status(self):
        """Test 15: Conflict-free, fully resolved prescription qualifies as READY_FOR_SAFETY_ANALYSIS."""
        res = self.pipeline.ingest_manual(["Warfarin 5 mg", "Atorvastatin 20 mg"])
        self.assertEqual(res.overall_status, PrescriptionStatus.READY_FOR_SAFETY_ANALYSIS)
        self.assertTrue(res.phase4_eligible)

    def test_16_blocked_resolution_status(self):
        """Test 16: Conflicting strengths on manual list forces PARTIAL_REVIEW."""
        res = self.pipeline.ingest_manual(["Warfarin 5 mg", "Warfarin 2 mg"])
        self.assertEqual(res.overall_status, PrescriptionStatus.PARTIAL_REVIEW)
        self.assertFalse(res.phase4_eligible)

    def test_17_phase4_handoff_allowed(self):
        """Test 17: to_phase4_input() returns canonical list strictly for eligible prescriptions."""
        res = self.pipeline.ingest_manual(["Warfarin 5 mg", "Amiodarone 200 mg"])
        p4_input = res.to_phase4_input()
        self.assertEqual(p4_input, ["amiodarone", "warfarin"])

    def test_18_phase4_handoff_blocked(self):
        """Test 18: to_phase4_input() raises ValueError when prescription is unready."""
        res = self.pipeline.ingest_manual(["Warfarin 5 mg", "UnknownDrugXYZ"])
        with self.assertRaises(ValueError):
            res.to_phase4_input()

    def test_19_deterministic_repeated_processing(self):
        """Test 19: Repeated processing of identical input produces bit-for-bit identical outputs."""
        inp = PrescriptionInput(
            input_type=InputType.MANUAL_LIST,
            input_id="fixed-test-id",
            manual_medications=["Warfarin 5 mg", "Amiodarone 200 mg"]
        )
        res1 = self.pipeline.ingest(inp).to_dict()
        res2 = self.pipeline.ingest(inp).to_dict()
        self.assertEqual(res1, res2)

    def test_20_serialization_roundtrip(self):
        """Test 20: Full pipeline output serializes to dict and deserializes completely."""
        res = self.pipeline.ingest_manual(["Warfarin 5 mg", "Amiodarone 200 mg"])
        d = res.to_dict()
        from src.ocr.aggregator import PrescriptionMedicationList
        restored = PrescriptionMedicationList.from_dict(d)
        self.assertEqual(restored.prescription_id, res.prescription_id)
        self.assertEqual(restored.overall_status, res.overall_status)
        self.assertEqual(restored.phase4_eligible, res.phase4_eligible)
        self.assertEqual(len(restored.resolved_medications), 2)

    def test_21_no_clinical_inference_in_ingestion(self):
        """Test 21: Ingestion pipeline contains zero clinical decision-making methods."""
        self.assertFalse(hasattr(self.pipeline, "analyze_interactions"))
        self.assertFalse(hasattr(self.pipeline, "predict_clinical_risk"))
        self.assertFalse(hasattr(self.pipeline, "prescribe"))

    def test_22_phase4_unchanged(self):
        """Test 22: Phase 4 SafetyEngine remains untouched and executes seamlessly with pipeline output."""
        engine = SafetyEngine()
        res = self.pipeline.ingest_manual(["Warfarin 5 mg", "Amiodarone 200 mg"])
        p4_drugs = res.to_phase4_input()
        finding = engine.analyze_pair(p4_drugs[0], p4_drugs[1])
        self.assertIn(finding.decision.value, ("CRITICAL", "ADVISORY"))


if __name__ == "__main__":
    unittest.main()
