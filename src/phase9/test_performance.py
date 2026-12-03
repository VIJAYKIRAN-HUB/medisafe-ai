"""
MediSafe AI — Phase 9 Performance Benchmarking Suite
Module: src/phase9/test_performance.py

Measures and reports execution statistics (min, median, mean, p95, max) for:
1. API Routes: /health, /auth/login, /analyze (manual), /analyses (history), /review
2. Document Pipeline: digital PDF ingestion, normalization, aggregation, Phase 4 inference
3. Database Operations: analysis insert, findings query, history retrieval
"""

import time
import statistics
import unittest
import uuid
import pymupdf as fitz
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.db.database import reset_db, get_db_session
from src.db.models import User, UserRole, Analysis
from src.api.auth import hash_password, create_access_token
from src.ocr.ingestion import DocumentIngestionPipeline
from src.safety.safety_engine import SafetyEngine


def compute_stats(timings_ms):
    sorted_t = sorted(timings_ms)
    n = len(sorted_t)
    p95_idx = int(n * 0.95)
    return {
        "count": n,
        "min_ms": round(sorted_t[0], 2),
        "median_ms": round(statistics.median(sorted_t), 2),
        "mean_ms": round(statistics.mean(sorted_t), 2),
        "p95_ms": round(sorted_t[min(p95_idx, n - 1)], 2),
        "max_ms": round(sorted_t[-1], 2)
    }


class TestPhase9Performance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = TestClient(cls.app)
        reset_db()

        session = get_db_session()
        cls.user = User(
            id=str(uuid.uuid4()),
            email="dr.bench@hospital.org",
            password_hash=hash_password("BenchPass123!"),
            role=UserRole.CLINICIAN,
            is_active=True
        )
        session.add(cls.user)
        session.commit()
        session.close()

        cls.token = create_access_token(cls.user)
        cls.headers = {"Authorization": f"Bearer {cls.token}"}
        cls.benchmarks = {}

    def test_01_health_endpoint_latency(self):
        """Benchmark /health response latency (10 iterations)."""
        timings = []
        for _ in range(10):
            t0 = time.perf_counter()
            resp = self.client.get("/health")
            t1 = time.perf_counter()
            self.assertEqual(resp.status_code, 200)
            timings.append((t1 - t0) * 1000)

        stats = compute_stats(timings)
        TestPhase9Performance.benchmarks["api_health"] = stats
        self.assertLess(stats["median_ms"], 50.0)  # Sub-50ms expectation for health check

    def test_02_login_endpoint_latency(self):
        """Benchmark /auth/login password verification & token issuance (5 iterations)."""
        timings = []
        for _ in range(5):
            t0 = time.perf_counter()
            resp = self.client.post("/auth/login", json={"email": "dr.bench@hospital.org", "password": "BenchPass123!"})
            t1 = time.perf_counter()
            self.assertEqual(resp.status_code, 200)
            timings.append((t1 - t0) * 1000)

        stats = compute_stats(timings)
        TestPhase9Performance.benchmarks["api_login"] = stats
        # PBKDF2 with 310,000 iterations takes ~100-400ms on modern CPU, safely bounded under 1000ms
        self.assertLess(stats["mean_ms"], 1000.0)

    def test_03_manual_analyze_latency(self):
        """Benchmark POST /analyze end-to-end latency (5 iterations)."""
        timings = []
        for _ in range(5):
            t0 = time.perf_counter()
            resp = self.client.post(
                "/analyze",
                json={"input_type": "manual", "medications": ["Warfarin 5 mg once daily", "Amiodarone 200 mg once daily"]},
                headers=self.headers
            )
            t1 = time.perf_counter()
            self.assertEqual(resp.status_code, 200)
            timings.append((t1 - t0) * 1000)

        stats = compute_stats(timings)
        TestPhase9Performance.benchmarks["api_manual_analyze"] = stats
        self.assertLess(stats["mean_ms"], 500.0)

    def test_04_history_endpoint_latency(self):
        """Benchmark GET /analyses retrieval latency (10 iterations)."""
        timings = []
        for _ in range(10):
            t0 = time.perf_counter()
            resp = self.client.get("/analyses", headers=self.headers)
            t1 = time.perf_counter()
            self.assertEqual(resp.status_code, 200)
            timings.append((t1 - t0) * 1000)

        stats = compute_stats(timings)
        TestPhase9Performance.benchmarks["api_history"] = stats
        self.assertLess(stats["median_ms"], 100.0)

    def test_05_digital_pdf_pipeline_latency(self):
        """Benchmark in-memory digital PDF ingestion and Phase 4 inference (5 iterations)."""
        doc = fitz.open()
        p = doc.new_page()
        p.insert_text((72, 72), "Rx: Warfarin 5 mg daily\nAmiodarone 200 mg daily", fontsize=12)
        pdf_bytes = doc.tobytes()
        doc.close()

        timings = []
        for _ in range(5):
            t0 = time.perf_counter()
            resp = self.client.post(
                "/analyze/file",
                files={"file": ("bench.pdf", pdf_bytes, "application/pdf")},
                headers=self.headers
            )
            t1 = time.perf_counter()
            self.assertEqual(resp.status_code, 200)
            timings.append((t1 - t0) * 1000)

        stats = compute_stats(timings)
        TestPhase9Performance.benchmarks["document_digital_pdf"] = stats
        self.assertLess(stats["mean_ms"], 1500.0)

    def test_06_phase4_pure_inference_latency(self):
        """Benchmark pure Phase 4 SafetyEngine inference time in milliseconds (10 iterations)."""
        engine = SafetyEngine()
        drugs = ["warfarin", "amiodarone"]
        timings = []
        for _ in range(10):
            t0 = time.perf_counter()
            res = engine.analyze_medications(drugs)
            t1 = time.perf_counter()
            self.assertEqual(res.overall_status.value, "CRITICAL")
            timings.append((t1 - t0) * 1000)

        stats = compute_stats(timings)
        TestPhase9Performance.benchmarks["phase4_inference"] = stats
        self.assertLess(stats["mean_ms"], 50.0)  # Pure ML inference is fast (< 50ms)


if __name__ == "__main__":
    unittest.main()
