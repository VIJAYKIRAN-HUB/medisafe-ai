"""
MediSafe AI — Authentication & RBAC Unit Tests
Module: src/api/test_auth.py
"""

import unittest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.db.database import get_db, reset_db, get_engine
from src.db.models import User, UserRole
from src.api.auth import hash_password, verify_password, create_access_token


class TestAuthAndRBAC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = TestClient(cls.app)
        reset_db()

    def test_01_password_hashing_and_verification(self):
        plain = "SuperSecretPassword123!"
        hashed = hash_password(plain)

        self.assertTrue(hashed.startswith("pbkdf2_sha256$"))
        self.assertNotEqual(plain, hashed)
        self.assertTrue(verify_password(plain, hashed))
        self.assertFalse(verify_password("WrongPassword!", hashed))

    def test_02_user_registration(self):
        resp = self.client.post("/auth/register", json={
            "email": "dr.karan@hospital.org",
            "password": "ClinicalPassword2026!",
            "role": "CLINICIAN"
        })
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["email"], "dr.karan@hospital.org")
        self.assertEqual(data["role"], "CLINICIAN")
        self.assertNotIn("password", data)
        self.assertNotIn("password_hash", data)

    def test_03_duplicate_registration_rejected(self):
        resp = self.client.post("/auth/register", json={
            "email": "dr.karan@hospital.org",
            "password": "AnotherPassword123!",
            "role": "CLINICIAN"
        })
        self.assertEqual(resp.status_code, 409)

    def test_04_successful_login(self):
        resp = self.client.post("/auth/login", json={
            "email": "dr.karan@hospital.org",
            "password": "ClinicalPassword2026!"
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("access_token", data)
        self.assertEqual(data["token_type"], "bearer")
        self.assertEqual(data["user"]["email"], "dr.karan@hospital.org")

    def test_05_invalid_login_rejected(self):
        resp = self.client.post("/auth/login", json={
            "email": "dr.karan@hospital.org",
            "password": "IncorrectPassword!"
        })
        self.assertEqual(resp.status_code, 401)

    def test_06_protected_get_me(self):
        # Login
        login_resp = self.client.post("/auth/login", json={
            "email": "dr.karan@hospital.org",
            "password": "ClinicalPassword2026!"
        })
        token = login_resp.json()["access_token"]

        # Call /auth/me with Bearer token
        resp = self.client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["email"], "dr.karan@hospital.org")

        # Call /auth/me without token -> 401
        unauth_resp = self.client.get("/auth/me")
        self.assertEqual(unauth_resp.status_code, 401)

    def test_07_rbac_admin_vs_clinician(self):
        # Register an admin
        admin_resp = self.client.post("/auth/register", json={
            "email": "admin@hospital.org",
            "password": "AdminPassword2026!",
            "role": "ADMIN"
        })
        self.assertEqual(admin_resp.status_code, 201)

        # Login as admin
        admin_token = self.client.post("/auth/login", json={
            "email": "admin@hospital.org",
            "password": "AdminPassword2026!"
        }).json()["access_token"]

        # Login as clinician
        clinician_token = self.client.post("/auth/login", json={
            "email": "dr.karan@hospital.org",
            "password": "ClinicalPassword2026!"
        }).json()["access_token"]

        # Admin accesses /auth/users -> 200 OK
        resp_admin = self.client.get("/auth/users", headers={"Authorization": f"Bearer {admin_token}"})
        self.assertEqual(resp_admin.status_code, 200)
        self.assertGreaterEqual(len(resp_admin.json()), 2)

        # Clinician attempts /auth/users -> 403 Forbidden
        resp_clinician = self.client.get("/auth/users", headers={"Authorization": f"Bearer {clinician_token}"})
        self.assertEqual(resp_clinician.status_code, 403)


if __name__ == "__main__":
    unittest.main()
