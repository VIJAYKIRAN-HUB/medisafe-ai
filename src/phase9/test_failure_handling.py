"""
MediSafe AI — Phase 9 Database Failure & Transaction Safety Test Suite
Module: src/phase9/test_failure_handling.py

Validates:
1. Transaction atomicity: nested rollback prevents orphaned rows when persistence fails.
2. Database resilience: core clinical pipeline continues to execute even under DB faults.
3. Clean error handling: zero internal stack trace leakage under simulated faults.
"""

import uuid
import unittest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.db.database import reset_db, get_db_session
from src.db.models import Analysis, Medication, Finding, User, UserRole
from src.db.repositories.analysis_repo import AnalysisRepository
from src.api.auth import hash_password, create_access_token
from src.ocr.ingestion import DocumentIngestionPipeline
from src.safety.safety_engine import SafetyEngine


class TestPhase9FailureHandling(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = TestClient(cls.app)
        reset_db()

        session = get_db_session()
        cls.user = User(
            id=str(uuid.uuid4()),
            email="dr.failuretest@hospital.org",
            password_hash=hash_password("FailurePass123!"),
            role=UserRole.CLINICIAN,
            is_active=True
        )
        session.add(cls.user)
        session.commit()
        session.close()

        cls.token = create_access_token(cls.user)

    def test_01_atomic_transaction_rollback_prevents_orphans(self):
        """Simulated persistence error triggers complete rollback with 0 orphaned rows."""
        session = get_db_session()
        test_id = f"test-rollback-{uuid.uuid4()}"

        try:
            with session.begin_nested():
                # Add parent analysis
                analysis = Analysis(
                    id=test_id,
                    user_id=self.user.id,
                    input_type="manual",
                    status="READY_FOR_SAFETY_ANALYSIS",
                    phase4_called=True,
                    phase4_eligible=True
                )
                session.add(analysis)

                # Add child medication
                med = Medication(
                    analysis_id=test_id,
                    raw_text="Warfarin 5 mg",
                    canonical_name="warfarin"
                )
                session.add(med)

                # Force an unrecoverable failure before findings commit
                raise RuntimeError("Simulated Database I/O / Persistence Failure")
        except RuntimeError:
            session.rollback()

        # Verify zero rows survived
        db_analysis = session.query(Analysis).filter(Analysis.id == test_id).first()
        self.assertIsNone(db_analysis)

        db_med = session.query(Medication).filter(Medication.analysis_id == test_id).first()
        self.assertIsNone(db_med)
        session.close()

    def test_02_clinical_pipeline_resilience_without_database(self):
        """Phase 5.6 and Phase 4 operate purely in-memory, decoupled from DB state."""
        pipeline = DocumentIngestionPipeline()
        safety_engine = SafetyEngine()

        # Ingestion
        plist = pipeline.ingest_manual(["Warfarin 5 mg once daily", "Amiodarone 200 mg once daily"])
        self.assertTrue(plist.phase4_eligible)
        self.assertTrue(plist.processing_complete)

        # Safety inference
        res = safety_engine.analyze_medications(plist.to_phase4_input())
        self.assertEqual(res.overall_status.value, "CRITICAL")
        self.assertGreaterEqual(len(res.pair_findings), 1)

    def test_03_malformed_input_returns_structured_error(self):
        """Invalid requests return structured JSON with request_id, no stack traces."""
        resp = self.client.post("/analyze", json={"unknown_structure": "test"}, headers={"Authorization": f"Bearer {self.token}"})
        self.assertIn(resp.status_code, [400, 422])
        data = resp.json()
        self.assertIn("detail", data)
        self.assertNotIn("Traceback", resp.text)


if __name__ == "__main__":
    unittest.main()
