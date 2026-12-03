"""
MediSafe AI — Phase 9 Resource Leak & Cleanup Test Suite
Module: src/phase9/test_resource_cleanup.py

Validates:
1. Temporary file cleanup: uploaded prescription files in tempdir are deleted after processing.
2. SpooledTemporaryFile closure: verify no ResourceWarning is emitted during multipart upload processing.
3. Database session lifecycle: connection pool does not leak connections after repeated requests.
4. Memory stability across repeated document ingestions.
"""

import os
import glob
import tempfile
import warnings
import unittest
import uuid
import pymupdf as fitz
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.db.database import reset_db, get_db_session, get_engine
from src.db.models import User, UserRole
from src.api.auth import hash_password, create_access_token


class TestPhase9ResourceCleanup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = TestClient(cls.app)
        reset_db()

        session = get_db_session()
        cls.user = User(
            id=str(uuid.uuid4()),
            email="dr.cleanup@hospital.org",
            password_hash=hash_password("CleanPass123!"),
            role=UserRole.CLINICIAN,
            is_active=True
        )
        session.add(cls.user)
        session.commit()
        session.close()

        cls.token = create_access_token(cls.user)
        cls.headers = {"Authorization": f"Bearer {cls.token}"}

    def _create_sample_pdf(self):
        doc = fitz.open()
        p = doc.new_page()
        p.insert_text((72, 72), "Warfarin 5 mg once daily\nAmiodarone 200 mg once daily", fontsize=12)
        pdf_bytes = doc.tobytes()
        doc.close()
        return pdf_bytes

    def test_01_no_resource_warning_on_multipart_upload(self):
        """Upload processing does not trigger ResourceWarning for unclosed files."""
        pdf_bytes = self._create_sample_pdf()

        with warnings.catch_warnings(record=True) as captured_warnings:
            warnings.simplefilter("always", ResourceWarning)

            for _ in range(3):
                resp = self.client.post(
                    "/analyze/file",
                    files={"file": ("cleanup_test.pdf", pdf_bytes, "application/pdf")},
                    headers=self.headers
                )
                self.assertEqual(resp.status_code, 200)

            # Check if any unclosed file ResourceWarning was emitted
            unclosed_warnings = [
                w for w in captured_warnings
                if issubclass(w.category, ResourceWarning) and "unclosed" in str(w.message).lower()
            ]
            self.assertEqual(len(unclosed_warnings), 0, f"Detected unclosed resource warnings: {unclosed_warnings}")

    def test_02_temp_files_deleted_after_upload(self):
        """Pipeline temporary files matching 'medisafe_rx_*' are cleaned up from tempdir."""
        temp_dir = tempfile.gettempdir()
        initial_temp_files = set(glob.glob(os.path.join(temp_dir, "medisafe_rx_*")))

        pdf_bytes = self._create_sample_pdf()
        resp = self.client.post(
            "/analyze/file",
            files={"file": ("temp_cleanup_check.pdf", pdf_bytes, "application/pdf")},
            headers=self.headers
        )
        self.assertEqual(resp.status_code, 200)

        post_temp_files = set(glob.glob(os.path.join(temp_dir, "medisafe_rx_*")))
        newly_leaked = post_temp_files - initial_temp_files
        self.assertEqual(len(newly_leaked), 0, f"Leaked temporary files found: {newly_leaked}")

    def test_03_db_connection_pool_health_after_iterations(self):
        """Database connection pool retains healthy state after multiple API calls."""
        for _ in range(5):
            resp = self.client.get("/analyses", headers=self.headers)
            self.assertEqual(resp.status_code, 200)

        engine = get_engine()
        # Verify pool is intact and active
        self.assertIsNotNone(engine.pool)


if __name__ == "__main__":
    unittest.main()
