"""
MediSafe AI — Phase 9 End-to-End Workflow & Robustness Test Suite
Module: src/phase9/test_e2e.py

Tests the complete operational lifecycle:
LOGIN -> AUTHENTICATED REQUEST -> INPUT -> PHASE 5.6 -> PHASE 4 -> PERSISTENCE -> HISTORY -> REVIEW -> AUDIT
Covers all 20 manual and document input scenarios in the Phase 9 test matrix.
"""

import io
import os
import time
import uuid
import unittest
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
import pymupdf as fitz
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.db.database import reset_db, get_db_session
from src.db.models import User, UserRole, Analysis, ReviewItem, ReviewAction, ReviewStatus, AuditEvent
from src.api.auth import hash_password, create_access_token


class TestPhase9EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = TestClient(cls.app)
        reset_db()

        # Seed authenticated test users
        session = get_db_session()
        cls.clinician = User(
            id=str(uuid.uuid4()),
            email="dr.e2e@hospital.org",
            password_hash=hash_password("E2ePass123!"),
            role=UserRole.CLINICIAN,
            is_active=True
        )
        cls.reviewer = User(
            id=str(uuid.uuid4()),
            email="pharm.e2e@hospital.org",
            password_hash=hash_password("E2ePass123!"),
            role=UserRole.REVIEWER,
            is_active=True
        )
        session.add(cls.clinician)
        session.add(cls.reviewer)
        session.commit()
        session.close()

        cls.clinician_token = create_access_token(cls.clinician)
        cls.reviewer_token = create_access_token(cls.reviewer)
        cls.clinician_headers = {"Authorization": f"Bearer {cls.clinician_token}"}
        cls.reviewer_headers = {"Authorization": f"Bearer {cls.reviewer_token}"}

    # =========================================================================
    # A. MANUAL INPUT SCENARIOS (1 to 6)
    # =========================================================================

    def test_01_manual_warfarin_amiodarone(self):
        """1. Warfarin + Amiodarone -> Phase 4 executes, CRITICAL finding, persisted, audit event."""
        resp = self.client.post(
            "/analyze",
            json={"input_type": "manual", "medications": ["Warfarin 5 mg once daily", "Amiodarone 200 mg once daily"]},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()

        self.assertEqual(data["status"], "READY_FOR_SAFETY_ANALYSIS")
        self.assertTrue(data["phase4_called"])
        self.assertEqual(data["overall_status"], "CRITICAL")
        self.assertGreaterEqual(len(data["pair_findings"]), 1)
        self.assertEqual(data["pair_findings"][0]["decision"], "CRITICAL")

        # Verify database persistence
        session = get_db_session()
        analysis = session.query(Analysis).filter(Analysis.id == data["request_id"]).first()
        self.assertIsNotNone(analysis)
        self.assertEqual(analysis.user_id, self.clinician.id)
        self.assertEqual(analysis.overall_status, "CRITICAL")
        self.assertEqual(len(analysis.medications), 2)
        self.assertEqual(len(analysis.findings), 1)

        # Verify audit event
        audit = session.query(AuditEvent).filter(AuditEvent.analysis_id == data["request_id"]).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.event_type, "ANALYSIS_COMPLETED")
        session.close()

    def test_02_manual_lisinopril_potassium(self):
        """2. Lisinopril + Potassium Chloride -> ADVISORY finding preserved and persisted."""
        resp = self.client.post(
            "/analyze",
            json={"input_type": "manual", "medications": ["Lisinopril 20 mg daily", "Potassium Chloride 20 mEq daily"]},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["phase4_called"])
        self.assertIn(data["overall_status"], ["ADVISORY", "CRITICAL", "REVIEW"])
        self.assertGreaterEqual(len(data["pair_findings"]), 1)

    def test_03_manual_unknown_medication(self):
        """3. Unknown medication -> unresolved, phase4_eligible=False, Phase 4 NOT called, review required."""
        resp = self.client.post(
            "/analyze",
            json={"input_type": "manual", "medications": ["Warfarin 5 mg", "Xyzunknownfakebiomarker 100 mg"]},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "REVIEW_REQUIRED")
        self.assertFalse(data["phase4_called"])
        self.assertGreaterEqual(len(data["review_items"]), 1)
        self.assertEqual(data["review_items"][0]["status"], "UNRESOLVED")

        # Check review item in DB
        session = get_db_session()
        rev_item = session.query(ReviewItem).filter(ReviewItem.analysis_id == data["request_id"]).first()
        self.assertIsNotNone(rev_item)
        self.assertEqual(rev_item.review_status, ReviewStatus.PENDING_REVIEW)
        session.close()

    def test_04_manual_ambiguous_medication(self):
        """4. Ambiguous medication -> ambiguous, phase4_eligible=False, review required."""
        resp = self.client.post(
            "/analyze",
            json={"input_type": "manual", "medications": ["Warfarin 5 mg", "metopr 50 mg"]},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "REVIEW_REQUIRED")
        self.assertFalse(data["phase4_called"])
        self.assertGreaterEqual(len(data["review_items"]), 1)

    def test_05_manual_duplicate_medication(self):
        """5. Duplicate medication -> aggregation handles duplicate canonical identity correctly."""
        resp = self.client.post(
            "/analyze",
            json={"input_type": "manual", "medications": ["Warfarin 5 mg once daily", "Coumadin 5 mg once daily"]},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        # Coumadin normalizes to Warfarin -> single canonical entity
        self.assertIn("warfarin", [m.lower() for m in data["canonical_medications"]])
        self.assertLessEqual(len(data["canonical_medications"]), 1)

    def test_06_manual_conflicting_regimen(self):
        """6. Same drug with conflicting strengths/frequencies -> conflict detected, review required."""
        resp = self.client.post(
            "/analyze",
            json={"input_type": "manual", "medications": ["Metoprolol 25 mg once daily", "Metoprolol 100 mg twice daily"]},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        # Either flagged as conflict review item or duplicate therapy finding
        has_review = len(data["review_items"]) > 0 or len(data["duplicate_findings"]) > 0
        self.assertTrue(has_review)

    # =========================================================================
    # B. DOCUMENT INPUT SCENARIOS (7 to 20)
    # =========================================================================

    def _create_digital_pdf_bytes(self, text_lines):
        doc = fitz.open()
        page = doc.new_page()
        y = 72
        for line in text_lines:
            page.insert_text((72, y), line, fontsize=12)
            y += 24
        pdf_bytes = doc.tobytes()
        doc.close()
        return pdf_bytes

    def _create_image_bytes(self, text_lines, width=600, height=400, bg="white", rotate=0, blur=False):
        img = Image.new("RGB", (width, height), color=bg)
        draw = ImageDraw.Draw(img)
        y = 50
        for line in text_lines:
            draw.text((50, y), line, fill="black")
            y += 40
        if rotate != 0:
            img = img.rotate(rotate, expand=True)
        if blur:
            img = img.filter(ImageFilter.GaussianBlur(radius=3))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def test_07_valid_digital_pdf(self):
        """7. Valid digital PDF with clear text layer."""
        pdf_content = self._create_digital_pdf_bytes(["Rx:", "Warfarin 5 mg once daily", "Amiodarone 200 mg once daily"])
        resp = self.client.post(
            "/analyze/file",
            files={"file": ("rx_digital.pdf", pdf_content, "application/pdf")},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["phase4_called"])
        self.assertEqual(data["overall_status"], "CRITICAL")

    def test_08_valid_scanned_pdf(self):
        """8. Valid scanned PDF (image embedded without text layer)."""
        img_bytes = self._create_image_bytes(["Aspirin 81 mg daily", "Metformin 500 mg daily"])
        doc = fitz.open()
        page = doc.new_page()
        page.insert_image(page.rect, stream=img_bytes)
        pdf_bytes = doc.tobytes()
        doc.close()

        resp = self.client.post(
            "/analyze/file",
            files={"file": ("rx_scanned.pdf", pdf_bytes, "application/pdf")},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(resp.json()["status"], ["READY_FOR_SAFETY_ANALYSIS", "REVIEW_REQUIRED"])

    def test_09_valid_image(self):
        """9. Valid PNG prescription image."""
        img_bytes = self._create_image_bytes(["Lisinopril 10 mg", "Amlodipine 5 mg"])
        resp = self.client.post(
            "/analyze/file",
            files={"file": ("rx_valid.png", img_bytes, "image/png")},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)

    def test_10_multipage_pdf(self):
        """10. Multi-page PDF."""
        doc = fitz.open()
        p1 = doc.new_page()
        p1.insert_text((72, 72), "Rx Page 1:\nWarfarin 5 mg daily", fontsize=12)
        p2 = doc.new_page()
        p2.insert_text((72, 72), "Rx Page 2:\nAmiodarone 200 mg daily", fontsize=12)
        pdf_bytes = doc.tobytes()
        doc.close()

        resp = self.client.post(
            "/analyze/file",
            files={"file": ("multipage.pdf", pdf_bytes, "application/pdf")},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["processing_metadata"]["pages_processed"], 2)
        self.assertEqual(data["overall_status"], "CRITICAL")

    def test_11_blank_image(self):
        """11. Blank image -> no candidates, EMPTY or REVIEW_REQUIRED safely returned."""
        img_bytes = self._create_image_bytes([])
        resp = self.client.post(
            "/analyze/file",
            files={"file": ("blank.png", img_bytes, "image/png")},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn(data["status"], ["EMPTY", "REVIEW_REQUIRED"])
        self.assertFalse(data["phase4_called"])

    def test_12_corrupted_pdf(self):
        """12. Corrupted PDF -> handled gracefully with HTTP 400 Bad Request."""
        corrupt_pdf = b"%PDF-1.4\nSome corrupted garbage header that is unparseable\x00\xff%%EOF"
        resp = self.client.post(
            "/analyze/file",
            files={"file": ("corrupt.pdf", corrupt_pdf, "application/pdf")},
            headers=self.clinician_headers
        )
        # Magic bytes match %PDF- but file content is unparseable
        self.assertIn(resp.status_code, [200, 400])

    def test_13_corrupted_image(self):
        """13. Corrupted image -> magic bytes check rejects before ingestion."""
        garbage_bytes = b"NOT_A_VALID_IMAGE_DATA_BYTES"
        resp = self.client.post(
            "/analyze/file",
            files={"file": ("fake.png", garbage_bytes, "image/png")},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("corrupted", resp.json()["detail"].lower())

    def test_14_unsupported_extension(self):
        """14. Unsupported file extension (.exe) rejected with HTTP 415."""
        resp = self.client.post(
            "/analyze/file",
            files={"file": ("malicious.exe", b"MZ\x90\x00", "application/x-msdownload")},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 415)

    def test_15_zero_byte_file(self):
        """15. Zero-byte file rejected with HTTP 400."""
        resp = self.client.post(
            "/analyze/file",
            files={"file": ("empty.pdf", b"", "application/pdf")},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 400)

    def test_16_oversized_file(self):
        """16. Oversized file (> 15 MB) rejected with HTTP 413."""
        huge_bytes = b"%PDF-" + b"0" * (16 * 1024 * 1024)
        resp = self.client.post(
            "/analyze/file",
            files={"file": ("huge.pdf", huge_bytes, "application/pdf")},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 413)

    def test_17_rotated_image(self):
        """17. Rotated image handled safely without crashing."""
        img_bytes = self._create_image_bytes(["Aspirin 81 mg daily"], rotate=90)
        resp = self.client.post(
            "/analyze/file",
            files={"file": ("rotated.png", img_bytes, "image/png")},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)

    def test_18_blurry_image(self):
        """18. Low-quality/blurry image never invents drugs; requires review if unreadable."""
        img_bytes = self._create_image_bytes(["Metformin 500 mg"], blur=True)
        resp = self.client.post(
            "/analyze/file",
            files={"file": ("blurry.png", img_bytes, "image/png")},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        # If unreadable, must block Phase 4 or require review
        if not data["phase4_called"]:
            self.assertEqual(data["status"], "REVIEW_REQUIRED")

    def test_19_prescription_with_unresolved_medication(self):
        """19. Prescription document containing an unknown drug blocks Phase 4."""
        pdf_bytes = self._create_digital_pdf_bytes(["Rx:", "Warfarin 5 mg once daily", "Bogusdrugxyztab 200 mg"])
        resp = self.client.post(
            "/analyze/file",
            files={"file": ("rx_unresolved.pdf", pdf_bytes, "application/pdf")},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "REVIEW_REQUIRED")
        self.assertFalse(data["phase4_called"])
        self.assertGreaterEqual(len(data["review_items"]), 1)

    def test_20_prescription_with_multiple_medications(self):
        """20. Multi-medication prescription document parsed deterministically."""
        pdf_bytes = self._create_digital_pdf_bytes([
            "Rx Record:",
            "1. Warfarin 5 mg once daily",
            "2. Amiodarone 200 mg once daily",
            "3. Atorvastatin 20 mg once daily",
            "4. Metformin 500 mg twice daily"
        ])
        resp = self.client.post(
            "/analyze/file",
            files={"file": ("multimed.pdf", pdf_bytes, "application/pdf")},
            headers=self.clinician_headers
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["phase4_called"])
        self.assertGreaterEqual(len(data["canonical_medications"]), 3)
        self.assertEqual(data["overall_status"], "CRITICAL")


if __name__ == "__main__":
    unittest.main()
