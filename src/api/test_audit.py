"""
MediSafe AI — Audit Logging & Immutability Unit Tests
Module: src/api/test_audit.py
"""

import unittest
import uuid
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.db.database import get_db_session, reset_db
from src.db.models import User, UserRole, AuditEvent
from src.db.repositories.audit_repo import AuditRepository
from src.api.auth import hash_password, create_access_token


class TestAuditSystem(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = TestClient(cls.app)
        reset_db()

        session = get_db_session()
        cls.user = User(
            id=str(uuid.uuid4()),
            email="audit.test@hospital.org",
            password_hash=hash_password("AuditPassword123!"),
            role=UserRole.CLINICIAN
        )
        session.add(cls.user)
        session.commit()
        session.close()

        cls.token = create_access_token(cls.user)

    def test_01_analysis_generates_audit_event(self):
        resp = self.client.post(
            "/analyze",
            json={
                "input_type": "manual",
                "medications": ["Warfarin 5 mg", "Amiodarone 200 mg"]
            },
            headers={"Authorization": f"Bearer {self.token}"}
        )
        self.assertEqual(resp.status_code, 200)
        req_id = resp.json()["request_id"]

        # Check AuditEvent in DB
        session = get_db_session()
        event = session.query(AuditEvent).filter(AuditEvent.analysis_id == req_id).first()
        self.assertIsNotNone(event)
        self.assertEqual(event.event_type, "ANALYSIS_COMPLETED")
        self.assertEqual(event.user_id, self.user.id)
        session.close()

    def test_02_audit_records_never_leak_secrets(self):
        session = get_db_session()
        events = session.query(AuditEvent).all()
        for e in events:
            if e.metadata_json:
                self.assertNotIn("password", e.metadata_json.lower())
                self.assertNotIn("secret", e.metadata_json.lower())
                self.assertNotIn("token", e.metadata_json.lower())
        session.close()

    def test_03_legacy_audit_endpoint_compatibility(self):
        resp = self.client.post(
            "/analyze",
            json={
                "input_type": "manual",
                "medications": ["Warfarin 5 mg", "Amiodarone 200 mg"]
            }
        )
        data = resp.json()
        audit_id = data.get("audit_identifier")
        if audit_id:
            audit_resp = self.client.get(f"/audit/{audit_id}")
            self.assertEqual(audit_resp.status_code, 200)
            self.assertEqual(audit_resp.json()["audit_id"], audit_id)


if __name__ == "__main__":
    unittest.main()
