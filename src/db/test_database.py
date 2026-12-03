"""
MediSafe AI — Database & Repository Unit Tests
Module: src/db/test_database.py
"""

import unittest
import uuid
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.db.database import Base
from src.db.models import (
    User,
    UserRole,
    Analysis,
    Medication,
    Finding,
    ReviewItem,
    ReviewAction,
    ReviewStatus,
    ReviewActionType,
    AuditEvent
)
from src.db.repositories.user_repo import UserRepository
from src.db.repositories.analysis_repo import AnalysisRepository
from src.db.repositories.review_repo import ReviewRepository
from src.db.repositories.audit_repo import AuditRepository


class TestDatabaseAndRepositories(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Use isolated in-memory SQLite database for deterministic unit tests
        cls.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(cls.engine)
        cls.SessionLocal = sessionmaker(bind=cls.engine, expire_on_commit=False)

    def setUp(self):
        self.session = self.SessionLocal()

    def tearDown(self):
        self.session.rollback()
        self.session.close()

    def test_01_user_repository_create_and_lookup(self):
        repo = UserRepository(self.session)
        user = repo.create(
            email="dr.smith@hospital.org",
            password_hash="fakehash123",
            role=UserRole.CLINICIAN
        )
        self.session.commit()

        self.assertIsNotNone(user.id)
        self.assertEqual(user.email, "dr.smith@hospital.org")
        self.assertEqual(user.role, UserRole.CLINICIAN)

        # Lookup by email
        found = repo.get_by_email("DR.SMITH@HOSPITAL.ORG")
        self.assertIsNotNone(found)
        self.assertEqual(found.id, user.id)

    def test_02_analysis_repository_atomic_creation(self):
        user_repo = UserRepository(self.session)
        user = user_repo.create("test_clinician@hospital.org", "hash", UserRole.CLINICIAN)
        self.session.commit()

        analysis_repo = AnalysisRepository(self.session)
        analysis_id = str(uuid.uuid4())

        meds = [
            {"canonical_name": "warfarin", "strength": "5mg", "frequency": "daily", "resolution_status": "RESOLVED"},
            {"canonical_name": "amiodarone", "strength": "200mg", "frequency": "daily", "resolution_status": "RESOLVED"}
        ]
        findings = [
            {
                "pair_id": "amiodarone||warfarin",
                "drug_a_raw": "amiodarone",
                "drug_b_raw": "warfarin",
                "drug_a_canonical": "amiodarone",
                "drug_b_canonical": "warfarin",
                "decision": "CRITICAL",
                "confidence": "HIGH_CONFIDENCE",
                "evidence_status": "KNOWN_DOCUMENTED_INTERACTION",
                "explanation_summary": "Bleeding hazard."
            }
        ]

        analysis = analysis_repo.create(
            analysis_id=analysis_id,
            input_type="manual",
            status="READY_FOR_SAFETY_ANALYSIS",
            phase4_called=True,
            phase4_eligible=True,
            user_id=user.id,
            overall_status="CRITICAL",
            medications=meds,
            findings=findings,
            idempotency_key="idemp-key-001"
        )
        self.session.commit()

        self.assertEqual(analysis.id, analysis_id)
        self.assertEqual(analysis.overall_status, "CRITICAL")
        self.assertEqual(len(analysis.medications), 2)
        self.assertEqual(len(analysis.findings), 1)

        # Check retrieval
        retrieved = analysis_repo.get_by_id(analysis_id, user_id=user.id)
        self.assertIsNotNone(retrieved)
        self.assertEqual(len(retrieved.findings), 1)
        self.assertEqual(retrieved.findings[0].decision, "CRITICAL")

    def test_03_idempotency_retrieval(self):
        analysis_repo = AnalysisRepository(self.session)
        existing = analysis_repo.get_by_idempotency_key("idemp-key-001")
        self.assertIsNotNone(existing)
        self.assertEqual(existing.overall_status, "CRITICAL")

    def test_04_review_item_and_action(self):
        user_repo = UserRepository(self.session)
        reviewer = user_repo.create("reviewer@hospital.org", "hash", UserRole.REVIEWER)
        self.session.commit()

        analysis_repo = AnalysisRepository(self.session)
        analysis_id = str(uuid.uuid4())
        analysis_repo.create(
            analysis_id=analysis_id,
            input_type="manual",
            status="REVIEW_REQUIRED",
            phase4_called=False,
            phase4_eligible=False,
            review_items=[
                {"candidate_id": "cand-1", "raw_text": "acunistat", "status": "UNRESOLVED", "reason": "Not in catalog"}
            ]
        )
        self.session.commit()

        review_repo = ReviewRepository(self.session)
        items = review_repo.list_queue(status=ReviewStatus.PENDING_REVIEW)
        target_item = [i for i in items if i.analysis_id == analysis_id][0]
        self.assertEqual(target_item.review_status, ReviewStatus.PENDING_REVIEW)

        # Record action
        action_rec = review_repo.record_action(
            review_item_id=target_item.id,
            reviewer_id=reviewer.id,
            action=ReviewActionType.CONFIRMED,
            notes="Clinician verified misspelling of Atorvastatin."
        )
        self.session.commit()

        self.assertIsNotNone(action_rec.id)
        self.assertEqual(target_item.review_status, ReviewStatus.REVIEWED)
        self.assertEqual(len(target_item.actions), 1)

    def test_05_audit_event_logging(self):
        audit_repo = AuditRepository(self.session)
        event = audit_repo.record_event(
            event_type="TEST_EVENT",
            user_id=None,
            analysis_id=str(uuid.uuid4()),
            metadata={"test_key": "test_val"}
        )
        self.session.commit()

        self.assertIsNotNone(event.id)
        self.assertEqual(event.event_type, "TEST_EVENT")

        events = audit_repo.list_events()
        self.assertTrue(any(e.event_id == event.event_id for e in events))


if __name__ == "__main__":
    unittest.main()
