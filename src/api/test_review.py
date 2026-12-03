"""
MediSafe AI — Human Review Queue & Workflow Unit Tests
Module: src/api/test_review.py
"""

import unittest
import uuid
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.db.database import get_db_session, reset_db
from src.db.models import User, UserRole, ReviewStatus, ReviewActionType, ReviewItem
from src.api.auth import hash_password, create_access_token


class TestHumanReviewWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = TestClient(cls.app)
        reset_db()

        session = get_db_session()
        cls.clinician = User(
            id=str(uuid.uuid4()),
            email="clinician@hospital.org",
            password_hash=hash_password("ClinicianPass1!"),
            role=UserRole.CLINICIAN
        )
        cls.reviewer = User(
            id=str(uuid.uuid4()),
            email="pharmacist.reviewer@hospital.org",
            password_hash=hash_password("ReviewerPass1!"),
            role=UserRole.REVIEWER
        )
        session.add(cls.clinician)
        session.add(cls.reviewer)
        session.commit()
        session.close()

        cls.clinician_token = create_access_token(cls.clinician)
        cls.reviewer_token = create_access_token(cls.reviewer)

    def test_01_blocked_analysis_creates_review_item(self):
        # Submit an analysis with an unresolved candidate
        resp = self.client.post(
            "/analyze",
            json={
                "input_type": "manual",
                "medications": ["Warfarin 5 mg", "acunistat 1 tab"]
            },
            headers={"Authorization": f"Bearer {self.clinician_token}"}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "REVIEW_REQUIRED")
        self.assertFalse(data["phase4_called"])
        self.assertGreaterEqual(len(data["review_items"]), 1)

        # Verify review queue contains the item
        q_resp = self.client.get("/review", headers={"Authorization": f"Bearer {self.reviewer_token}"})
        self.assertEqual(q_resp.status_code, 200)
        items = q_resp.json()
        self.assertGreaterEqual(len(items), 1)

        target_item = [i for i in items if "acunistat" in i["raw_text"].lower()][0]
        self.assertEqual(target_item["review_status"], "PENDING_REVIEW")

    def test_02_reviewer_actions_item_non_destructively(self):
        # Fetch pending item
        q_resp = self.client.get("/review", headers={"Authorization": f"Bearer {self.reviewer_token}"})
        items = q_resp.json()
        target_item = items[0]
        review_id = target_item["id"]

        # Pharmacist records review decision
        action_resp = self.client.post(
            f"/review/{review_id}/action",
            json={
                "action": "CONFIRMED",
                "notes": "Verified against patient chart: intended medication is Atorvastatin 20 mg."
            },
            headers={"Authorization": f"Bearer {self.reviewer_token}"}
        )
        self.assertEqual(action_resp.status_code, 200)
        data = action_resp.json()
        self.assertEqual(data["review_status"], "REVIEWED")
        self.assertGreaterEqual(len(data["actions"]), 1)
        self.assertEqual(data["actions"][0]["action"], "CONFIRMED")
        self.assertEqual(data["actions"][0]["reviewer_email"], "pharmacist.reviewer@hospital.org")

    def test_03_clinician_blocked_from_recording_review_actions(self):
        # Attempt review action as CLINICIAN (only REVIEWER or ADMIN allowed)
        q_resp = self.client.get("/review", headers={"Authorization": f"Bearer {self.reviewer_token}"})
        target_item = q_resp.json()[0]
        review_id = target_item["id"]

        blocked_resp = self.client.post(
            f"/review/{review_id}/action",
            json={"action": "DISMISSED", "notes": "Clinician attempt override"},
            headers={"Authorization": f"Bearer {self.clinician_token}"}
        )
        self.assertEqual(blocked_resp.status_code, 403)


if __name__ == "__main__":
    unittest.main()
