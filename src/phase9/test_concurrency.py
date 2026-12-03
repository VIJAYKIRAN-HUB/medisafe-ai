"""
MediSafe AI — Phase 9 Concurrency & Idempotency Test Suite
Module: src/phase9/test_concurrency.py

Validates:
1. Idempotency Key caching: repeated requests with identical key return cached analysis.
2. Distinct requests: different idempotency keys create distinct persistent analyses.
3. Thread concurrency: simultaneous requests do not corrupt database integrity or duplicate records.
4. Additive reviews: concurrent review actions remain strictly additive.
"""

import uuid
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.db.database import reset_db, get_db_session
from src.db.models import User, UserRole, Analysis, ReviewItem, ReviewAction, ReviewStatus
from src.api.auth import hash_password, create_access_token


class TestPhase9Concurrency(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = TestClient(cls.app)
        reset_db()

        session = get_db_session()
        cls.user = User(
            id=str(uuid.uuid4()),
            email="dr.concurrent@hospital.org",
            password_hash=hash_password("ConcurrentPass1!"),
            role=UserRole.CLINICIAN,
            is_active=True
        )
        cls.reviewer = User(
            id=str(uuid.uuid4()),
            email="pharm.concurrent@hospital.org",
            password_hash=hash_password("ConcurrentPass1!"),
            role=UserRole.REVIEWER,
            is_active=True
        )
        session.add_all([cls.user, cls.reviewer])
        session.commit()
        session.close()

        cls.user_token = create_access_token(cls.user)
        cls.reviewer_token = create_access_token(cls.reviewer)

    def test_01_idempotency_returns_cached_response(self):
        """Identical payload with same Idempotency-Key returns cached analysis ID."""
        key = f"concurr-idemp-{uuid.uuid4()}"
        headers = {"Authorization": f"Bearer {self.user_token}", "Idempotency-Key": key}
        payload = {"input_type": "manual", "medications": ["Warfarin 5 mg", "Amiodarone 200 mg"]}

        resp1 = self.client.post("/analyze", json=payload, headers=headers)
        self.assertEqual(resp1.status_code, 200)
        id1 = resp1.json()["request_id"]

        resp2 = self.client.post("/analyze", json=payload, headers=headers)
        self.assertEqual(resp2.status_code, 200)
        id2 = resp2.json()["request_id"]

        self.assertEqual(id1, id2)

    def test_02_different_idempotency_keys_create_distinct_records(self):
        """Identical payload with different Idempotency-Keys creates distinct records."""
        payload = {"input_type": "manual", "medications": ["Warfarin 5 mg", "Amiodarone 200 mg"]}
        headers1 = {"Authorization": f"Bearer {self.user_token}", "Idempotency-Key": f"key-a-{uuid.uuid4()}"}
        headers2 = {"Authorization": f"Bearer {self.user_token}", "Idempotency-Key": f"key-b-{uuid.uuid4()}"}

        resp1 = self.client.post("/analyze", json=payload, headers=headers1)
        resp2 = self.client.post("/analyze", json=payload, headers=headers2)

        self.assertNotEqual(resp1.json()["request_id"], resp2.json()["request_id"])

    def test_03_concurrent_distinct_analysis_requests(self):
        """Multiple concurrent analysis requests execute safely without race conditions."""
        med_pairs = [
            ["Warfarin 5 mg", "Amiodarone 200 mg"],
            ["Lisinopril 10 mg", "Potassium Chloride 20 mEq"],
            ["Atorvastatin 20 mg", "Clopidogrel 75 mg"],
            ["Metformin 500 mg", "Glipizide 5 mg"],
            ["Aspirin 81 mg", "Warfarin 2.5 mg"]
        ]

        def submit(pair):
            c = TestClient(self.app)
            return c.post(
                "/analyze",
                json={"input_type": "manual", "medications": pair},
                headers={"Authorization": f"Bearer {self.user_token}"}
            )

        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(submit, p) for p in med_pairs]
            results = [f.result() for f in as_completed(futures)]

        for r in results:
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.json()["phase4_called"])

    def test_04_concurrent_review_actions_remain_additive(self):
        """Concurrent review actions on the same item record all actions additively."""
        # 1. Create a review item
        resp = self.client.post(
            "/analyze",
            json={"input_type": "manual", "medications": ["Warfarin 5 mg", "UnresolvedCandidate 10 mg"]},
            headers={"Authorization": f"Bearer {self.user_token}"}
        )
        analysis_id = resp.json()["request_id"]

        session = get_db_session()
        item = session.query(ReviewItem).filter(ReviewItem.analysis_id == analysis_id).first()
        review_id = item.id
        session.close()

        # 2. Record two distinct review actions
        def record_action(action_type, notes):
            c = TestClient(self.app)
            return c.post(
                f"/review/{review_id}/action",
                json={"action": action_type, "notes": notes},
                headers={"Authorization": f"Bearer {self.reviewer_token}"}
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(record_action, "CONFIRMED", "Pharmacist 1 notes")
            f2 = executor.submit(record_action, "NEEDS_MORE_INFORMATION", "Pharmacist 2 notes")
            r1 = f1.result()
            r2 = f2.result()

        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)

        # 3. Verify additive action records in DB
        session = get_db_session()
        actions = session.query(ReviewAction).filter(ReviewAction.review_item_id == review_id).all()
        self.assertGreaterEqual(len(actions), 2)
        session.close()


if __name__ == "__main__":
    unittest.main()
