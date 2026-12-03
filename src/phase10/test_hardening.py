#!/usr/bin/env python3
"""
MediSafe AI — Phase 10.1 Deployment Hardening Regression Tests
Script: src/phase10/test_hardening.py

Tests:
1. Production Database Guard:
   - Production mode requires explicit MEDISAFE_DATABASE_URL
   - Production mode rejects SQLite URLs (startup & create_db_engine)
   - Production mode accepts valid PostgreSQL URLs
   - Development mode safely defaults to SQLite
   - Test mode safely isolates in-memory SQLite
2. Storage Root Environment Variable:
   - Default storage path resolves to workspace storage/prescriptions
   - MEDISAFE_STORAGE_ROOT overrides default storage path
   - Path traversal attempts (../) are strictly stripped and confined
   - UUID filenames and SHA-256 digests remain intact
3. Docker & Dependency Consistency:
   - Dockerfile excludes Tesseract and configures CPU PyTorch
   - requirements.txt defines runtime EasyOCR and PyMuPDF
4. Documentation Alignment:
   - README specifies EasyOCR, HistGradientBoosting, 310,000 PBKDF2 iterations
"""

import os
import sys
import unittest
import tempfile
import shutil
from pathlib import Path

# Add project root to sys.path
workspace_root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(workspace_root))

from src.db.database import (
    is_production_mode,
    get_database_url,
    create_db_engine,
    DEFAULT_DEV_DATABASE_URL,
    DEFAULT_TEST_DATABASE_URL
)
from src.storage.file_storage import FileStorageService, ALLOWED_EXTENSIONS


class TestDeploymentHardening(unittest.TestCase):

    def setUp(self):
        # Save original environment state
        self.orig_env = os.environ.get("MEDISAFE_ENVIRONMENT")
        self.orig_std_env = os.environ.get("ENVIRONMENT")
        self.orig_db_url = os.environ.get("MEDISAFE_DATABASE_URL")
        self.orig_test_db_url = os.environ.get("MEDISAFE_TEST_DATABASE_URL")
        self.orig_storage = os.environ.get("MEDISAFE_STORAGE_ROOT")

    def tearDown(self):
        # Restore environment state
        if self.orig_env is not None:
            os.environ["MEDISAFE_ENVIRONMENT"] = self.orig_env
        else:
            os.environ.pop("MEDISAFE_ENVIRONMENT", None)

        if self.orig_std_env is not None:
            os.environ["ENVIRONMENT"] = self.orig_std_env
        else:
            os.environ.pop("ENVIRONMENT", None)

        if self.orig_db_url is not None:
            os.environ["MEDISAFE_DATABASE_URL"] = self.orig_db_url
        else:
            os.environ.pop("MEDISAFE_DATABASE_URL", None)

        if self.orig_test_db_url is not None:
            os.environ["MEDISAFE_TEST_DATABASE_URL"] = self.orig_test_db_url
        else:
            os.environ.pop("MEDISAFE_TEST_DATABASE_URL", None)

        if self.orig_storage is not None:
            os.environ["MEDISAFE_STORAGE_ROOT"] = self.orig_storage
        else:
            os.environ.pop("MEDISAFE_STORAGE_ROOT", None)

    # =========================================================================
    # 1. Production Database Guard Tests
    # =========================================================================
    def test_production_guard_missing_url_fails(self):
        """Production mode must raise RuntimeError if MEDISAFE_DATABASE_URL is missing."""
        os.environ["MEDISAFE_ENVIRONMENT"] = "production"
        os.environ.pop("MEDISAFE_DATABASE_URL", None)
        self.assertTrue(is_production_mode())
        with self.assertRaises(RuntimeError) as ctx:
            get_database_url(is_test=False)
        self.assertIn("MEDISAFE_DATABASE_URL environment variable is required", str(ctx.exception))
        self.assertIn("Silent fallback to SQLite is strictly prohibited", str(ctx.exception))

    def test_production_guard_sqlite_url_fails(self):
        """Production mode must raise RuntimeError if MEDISAFE_DATABASE_URL is SQLite."""
        os.environ["MEDISAFE_ENVIRONMENT"] = "production"
        os.environ["MEDISAFE_DATABASE_URL"] = "sqlite:///data/prod.db"
        with self.assertRaises(RuntimeError) as ctx:
            get_database_url(is_test=False)
        self.assertIn("SQLite is strictly prohibited in production mode", str(ctx.exception))

    def test_production_guard_create_engine_sqlite_fails(self):
        """create_db_engine must reject SQLite URLs in production mode."""
        os.environ["MEDISAFE_ENVIRONMENT"] = "production"
        with self.assertRaises(RuntimeError) as ctx:
            create_db_engine(db_url="sqlite:///data/prod.db", is_test=False)
        self.assertIn("SQLite is strictly prohibited in production mode", str(ctx.exception))

    def test_production_guard_valid_postgresql_url_succeeds(self):
        """Production mode accepts valid PostgreSQL URLs without exposing credentials."""
        os.environ["MEDISAFE_ENVIRONMENT"] = "production"
        pg_url = "postgresql+psycopg://medisafe_user:secret_pass@db.hospital.internal:5432/medisafe_prod"
        os.environ["MEDISAFE_DATABASE_URL"] = pg_url
        resolved = get_database_url(is_test=False)
        self.assertEqual(resolved, pg_url)

    def test_development_fallback_preserves_sqlite(self):
        """Development mode continues to safely default to SQLite if URL is omitted."""
        os.environ["MEDISAFE_ENVIRONMENT"] = "development"
        os.environ.pop("MEDISAFE_DATABASE_URL", None)
        self.assertFalse(is_production_mode())
        resolved = get_database_url(is_test=False)
        self.assertEqual(resolved, DEFAULT_DEV_DATABASE_URL)

    def test_test_mode_isolates_in_memory_sqlite(self):
        """Test mode (is_test=True) continues to return test SQLite database."""
        os.environ["MEDISAFE_ENVIRONMENT"] = "production"  # Even in prod, is_test overrides
        os.environ.pop("MEDISAFE_TEST_DATABASE_URL", None)
        resolved = get_database_url(is_test=True)
        self.assertEqual(resolved, DEFAULT_TEST_DATABASE_URL)

    # =========================================================================
    # 2. Storage Root Environment Variable Tests
    # =========================================================================
    def test_default_storage_root(self):
        """FileStorageService defaults to workspace storage/prescriptions when env unset."""
        os.environ.pop("MEDISAFE_STORAGE_ROOT", None)
        storage = FileStorageService()
        expected = (workspace_root / "storage" / "prescriptions").resolve()
        self.assertEqual(storage.base_dir, expected)

    def test_storage_root_environment_override(self):
        """MEDISAFE_STORAGE_ROOT environment variable overrides default storage directory."""
        temp_dir = tempfile.mkdtemp(prefix="medisafe_storage_test_")
        try:
            os.environ["MEDISAFE_STORAGE_ROOT"] = temp_dir
            storage = FileStorageService()
            self.assertEqual(storage.base_dir, Path(temp_dir).resolve())

            # Store a test file and verify it writes into temp_dir
            stored = storage.store_file(b"%PDF-1.4\nTest content", "prescription.pdf", "application/pdf")
            self.assertTrue(stored.storage_path.exists())
            self.assertTrue(str(stored.storage_path).startswith(str(Path(temp_dir).resolve())))
            self.assertEqual(len(stored.sha256_hash), 64)
            storage.delete_file(stored.storage_reference)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_storage_path_traversal_protection(self):
        """Path traversal sequences (../../) are stripped and confined inside storage root."""
        temp_dir = tempfile.mkdtemp(prefix="medisafe_traversal_")
        try:
            os.environ["MEDISAFE_STORAGE_ROOT"] = temp_dir
            storage = FileStorageService()
            stored = storage.store_file(b"test data", "../../evil_traversal.pdf", "application/pdf")
            self.assertTrue(str(stored.storage_path).startswith(str(Path(temp_dir).resolve())))
            self.assertFalse(stored.original_filename.startswith(".."))
            storage.delete_file(stored.storage_reference)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    # =========================================================================
    # 3. Docker & Dependency Consistency Tests
    # =========================================================================
    def test_dockerfile_consistency(self):
        """Dockerfile specifies python:3.11-slim, CPU PyTorch, and excludes Tesseract."""
        dockerfile = workspace_root / "Dockerfile"
        content = dockerfile.read_text(encoding="utf-8")
        self.assertIn("FROM python:3.11-slim as base", content)
        self.assertIn("download.pytorch.org/whl/cpu", content)
        self.assertNotIn("tesseract-ocr", content)
        self.assertIn("USER medisafe", content)

    def test_requirements_consistency(self):
        """requirements.txt defines easyocr, pymupdf, psycopg, and ML dependencies."""
        req_file = workspace_root / "requirements.txt"
        content = req_file.read_text(encoding="utf-8")
        self.assertIn("easyocr", content)
        self.assertIn("pymupdf", content)
        self.assertIn("psycopg", content)
        self.assertIn("scikit-learn", content)
        self.assertNotIn("tesseract", content)

    # =========================================================================
    # 4. Documentation Consistency Tests
    # =========================================================================
    def test_readme_consistency(self):
        """README.md correctly states EasyOCR, HistGradientBoosting, and 310,000 PBKDF2 iterations."""
        readme = workspace_root / "README.md"
        content = readme.read_text(encoding="utf-8")
        self.assertIn("EasyOCR", content)
        self.assertIn("HistGradientBoosting", content)
        self.assertIn("310,000", content)
        self.assertNotIn("LightGBM", content)


if __name__ == "__main__":
    unittest.main()
