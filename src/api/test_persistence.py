"""
MediSafe AI — Persistence & History Integration Unit Tests
Module: src/api/test_persistence.py
"""

import unittest
import uuid
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.api.app import create_app
from src.db.database import get_db_session, reset_db
from src.db.models import Analysis, Medication, Finding, User, UserRole
from src.api.auth import hash_password, create_access_token


class TestPersistenceAndHistory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = TestClient(cls.app)
        reset_db()

        # Seed two distinct clinical users
        session = get_db_session()
        cls.user1 = User(
            id=str(uuid.uuid4()),
            email="dr.user1@hospital.org",
            password_hash=hash_password("PassUser123!"),
            role=UserRole.CLINICIAN
        )
        cls.user2 = User(
            id=str(uuid.uuid4()),
            email="dr.user2@hospital.org",
            password_hash=hash_password("PassUser456!"),
            role=UserRole.CLINICIAN
        )
        session.add(cls.user1)
        session.add(cls.user2)
        session.commit()
        session.close()

        cls.token1 = create_access_token(cls.user1)
        cls.token2 = create_access_token(cls.user2)

    def test_01_analyze_persists_to_database(self):
        resp = self.client.post(
            "/analyze",
            json={
                "input_type": "manual",
                "medications": ["Warfarin 5 mg once daily", "Amiodarone 200 mg once daily"]
            },
            headers={"Authorization": f"Bearer {self.token1}"}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        analysis_id = data["request_id"]
        self.assertEqual(data["overall_status"], "CRITICAL")

        # Verify record in database
        session = get_db_session()
        db_analysis = session.query(Analysis).filter(Analysis.id == analysis_id).first()
        self.assertIsNotNone(db_analysis)
        self.assertEqual(db_analysis.user_id, self.user1.id)
        self.assertEqual(db_analysis.overall_status, "CRITICAL")
        self.assertEqual(len(db_analysis.medications), 2)
        self.assertEqual(len(db_analysis.findings), 1)
        session.close()

    def test_02_idempotency_key_caching(self):
        idemp_key = f"idemp-test-{uuid.uuid4()}"
        headers = {
            "Authorization": f"Bearer {self.token1}",
            "Idempotency-Key": idemp_key
        }
        # First call
        resp1 = self.client.post(
            "/analyze",
            json={"input_type": "manual", "medications": ["Warfarin 5 mg", "Amiodarone 200 mg"]},
            headers=headers
        )
        self.assertEqual(resp1.status_code, 200)
        first_id = resp1.json()["request_id"]

        # Second call with identical idempotency key
        resp2 = self.client.post(
            "/analyze",
            json={"input_type": "manual", "medications": ["Warfarin 5 mg", "Amiodarone 200 mg"]},
            headers=headers
        )
        self.assertEqual(resp2.status_code, 200)
        second_id = resp2.json()["request_id"]

        # Must return the exact cached analysis ID without recomputing
        self.assertEqual(first_id, second_id)

    def test_03_history_list_rbac_isolation(self):
        # User 1 lists analyses -> should see their own analyses
        resp1 = self.client.get("/analyses", headers={"Authorization": f"Bearer {self.token1}"})
        self.assertEqual(resp1.status_code, 200)
        items1 = resp1.json()["items"]
        self.assertGreaterEqual(len(items1), 1)

        # User 2 lists analyses -> should see 0 analyses
        resp2 = self.client.get("/analyses", headers={"Authorization": f"Bearer {self.token2}"})
        self.assertEqual(resp2.status_code, 200)
        items2 = resp2.json()["items"]
        self.assertEqual(len(items2), 0)

    def test_04_unauthorized_analysis_inspection_blocked(self):
        # Create an analysis for User 1
        resp = self.client.post(
            "/analyze",
            json={"input_type": "manual", "medications": ["Lisinopril 20 mg", "Potassium Chloride 20 mEq"]},
            headers={"Authorization": f"Bearer {self.token1}"}
        )
        analysis_id = resp.json()["request_id"]

        # User 1 accesses it -> 200 OK
        ok_resp = self.client.get(f"/analyses/{analysis_id}", headers={"Authorization": f"Bearer {self.token1}"})
        self.assertEqual(ok_resp.status_code, 200)

        # User 2 attempts to inspect User 1's analysis -> 403 Forbidden
        blocked_resp = self.client.get(f"/analyses/{analysis_id}", headers={"Authorization": f"Bearer {self.token2}"})
        self.assertEqual(blocked_resp.status_code, 403)


if __name__ == "__main__":
    unittest.main()
