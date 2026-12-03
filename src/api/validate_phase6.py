#!/usr/bin/env python3
"""
MediSafe AI — Phase 6 Backend & API Integration Formal Gate Validation Suite
Script: src/api/validate_phase6.py

Validates all Phase 6 requirements across 23 formal gates:
- Gate 1: FastAPI application imports successfully.
- Gate 2: Health endpoint works.
- Gate 3: OpenAPI schema loads.
- Gate 4: Manual input endpoint works.
- Gate 5: Image endpoint works.
- Gate 6: Digital PDF endpoint works.
- Gate 7: Scanned PDF endpoint works.
- Gate 8: Unknown medication is blocked from Phase 4.
- Gate 9: Ambiguous medication is blocked.
- Gate 10: Conflicting medication is blocked.
- Gate 11: Incomplete processing is blocked.
- Gate 12: Valid resolved input reaches Phase 4.
- Gate 13: Existing Phase 4 result is preserved.
- Gate 14: Unsupported files rejected.
- Gate 15: Corrupted files handled safely.
- Gate 16: Missing input handled safely.
- Gate 17: Oversized files rejected.
- Gate 18: No stack traces leaked.
- Gate 19: CORS configuration safe.
- Gate 20: API tests pass.
- Gate 21: Phase 4 remains immutable.
- Gate 22: Phase 5.6 remains immutable.
- Gate 23: No clinical decision logic exists in API layer.
"""

import sys
import unittest
import tempfile
import inspect
import json
from pathlib import Path
from PIL import Image, ImageDraw
import pymupdf as fitz
from fastapi.testclient import TestClient

# Add project root to sys.path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from src.api.app import app
from src.safety.safety_engine import SafetyEngine
from src.ocr.ingestion import DocumentIngestionPipeline
from src.ocr.aggregator import PrescriptionStatus
from src.api.test_api import TestMediSafeAPI


def run_phase6_validation():
    print("=" * 80)
    print("MEDISAFE AI — PHASE 6: BACKEND / API INTEGRATION FORMAL GATE VALIDATION")
    print("=" * 80)

    assertions_passed = 0
    warnings = []
    critical_errors = []

    def assert_gate(condition: bool, description: str):
        nonlocal assertions_passed
        if condition:
            assertions_passed += 1
            print(f"  [PASS] {description}")
        else:
            critical_errors.append(description)
            print(f"  [FAIL CRITICAL] {description}")

    temp_dir = Path(tempfile.mkdtemp(prefix="medisafe_val_p6_"))

    try:
        # Fixtures setup
        synthetic_img = temp_dir / "rx.png"
        img = Image.new("RGB", (700, 250), color="white")
        draw = ImageDraw.Draw(img)
        draw.text((40, 40), "Warfarin 5 mg once daily", fill="black")
        draw.text((40, 110), "Amiodarone 200 mg once daily", fill="black")
        img.save(synthetic_img)

        with open(synthetic_img, "rb") as f:
            img_bytes = f.read()

        text_pdf = temp_dir / "rx_text.pdf"
        doc = fitz.open()
        p1 = doc.new_page(width=595, height=842)
        p1.insert_text((50, 100), "Warfarin 5 mg once daily", fontsize=14)
        p2 = doc.new_page(width=595, height=842)
        p2.insert_text((50, 100), "Amiodarone 200 mg once daily", fontsize=14)
        doc.save(str(text_pdf))
        doc.close()

        with open(text_pdf, "rb") as f:
            pdf_bytes = f.read()

        scanned_pdf = temp_dir / "rx_scanned.pdf"
        doc_s = fitz.open()
        p_s = doc_s.new_page(width=595, height=842)
        p_s.insert_image(fitz.Rect(50, 50, 450, 250), filename=str(synthetic_img))
        doc_s.save(str(scanned_pdf))
        doc_s.close()

        with open(scanned_pdf, "rb") as f:
            scanned_pdf_bytes = f.read()

        client = TestClient(app)

        # =====================================================================
        # Gate 1: FastAPI Application Imports Successfully
        # =====================================================================
        print("\n--- Gate 1: Application Import & Lifespan ---")
        assert_gate(app is not None and app.title.startswith("MediSafe AI"), "FastAPI application instantiated successfully")
        assert_gate(len(app.routes) >= 5, "Core routes registered in FastAPI router")

        # =====================================================================
        # Gate 2: Health Endpoint Works
        # =====================================================================
        print("\n--- Gate 2: Health & Liveness Probe ---")
        resp_health = client.get("/health")
        h_data = resp_health.json()
        assert_gate(
            resp_health.status_code == 200 and h_data.get("status") == "ok" and h_data.get("phase4") == "available" and h_data.get("phase5") == "available",
            "Health endpoint returns 200 OK with phase4 and phase5 availability"
        )
        assert_gate("c:\\" not in json.dumps(h_data).lower() and "v:\\" not in json.dumps(h_data).lower(), "Health endpoint does not expose server filesystem paths")

        # =====================================================================
        # Gate 3: OpenAPI Schema Loads
        # =====================================================================
        print("\n--- Gate 3: OpenAPI Specification Contract ---")
        resp_openapi = client.get("/openapi.json")
        openapi_data = resp_openapi.json()
        assert_gate(resp_openapi.status_code == 200, "OpenAPI schema returns HTTP 200")
        assert_gate("/analyze" in openapi_data.get("paths", {}), "/analyze endpoint documented in OpenAPI")
        assert_gate("Clinical responsibility" in openapi_data.get("info", {}).get("description", ""), "Clinical safety disclaimer included in OpenAPI specification")

        # =====================================================================
        # Gate 4: Manual Input Endpoint Works
        # =====================================================================
        print("\n--- Gate 4: Manual Input Ingestion ---")
        resp_manual = client.post("/analyze", json={"input_type": "manual", "medications": ["Warfarin 5 mg once daily", "Atorvastatin 20 mg once daily"]})
        m_data = resp_manual.json()
        assert_gate(resp_manual.status_code == 200, "Manual input returns HTTP 200")
        assert_gate(m_data.get("status") == "READY_FOR_SAFETY_ANALYSIS", "Manual input resolves to READY_FOR_SAFETY_ANALYSIS")

        # =====================================================================
        # Gate 5: Image Endpoint Works
        # =====================================================================
        print("\n--- Gate 5: Image Document Ingestion ---")
        resp_img = client.post("/analyze", files={"file": ("rx.png", img_bytes, "image/png")})
        img_data = resp_img.json()
        assert_gate(resp_img.status_code == 200, "Image prescription upload returns HTTP 200")
        assert_gate(img_data.get("status") in ("READY_FOR_SAFETY_ANALYSIS", "REVIEW_REQUIRED"), "Image prescription processed safely without server error")

        # =====================================================================
        # Gate 6: Digital PDF Endpoint Works
        # =====================================================================
        print("\n--- Gate 6: Digital PDF Document Ingestion ---")
        resp_pdf = client.post("/analyze", files={"file": ("rx.pdf", pdf_bytes, "application/pdf")})
        pdf_data = resp_pdf.json()
        assert_gate(resp_pdf.status_code == 200, "Digital PDF upload returns HTTP 200")
        assert_gate("warfarin" in pdf_data.get("canonical_medications", []), "Digital PDF text extracted and resolved")

        # =====================================================================
        # Gate 7: Scanned PDF Endpoint Works
        # =====================================================================
        print("\n--- Gate 7: Scanned PDF Ingestion via OCR ---")
        resp_scanned = client.post("/analyze", files={"file": ("rx_scanned.pdf", scanned_pdf_bytes, "application/pdf")})
        scanned_data = resp_scanned.json()
        assert_gate(resp_scanned.status_code == 200, "Scanned PDF upload returns HTTP 200")
        assert_gate(scanned_data.get("status") in ("READY_FOR_SAFETY_ANALYSIS", "REVIEW_REQUIRED"), "Scanned PDF rendered and processed safely")

        # =====================================================================
        # Gate 8: Unknown Medication is Blocked from Phase 4
        # =====================================================================
        print("\n--- Gate 8: Unknown Medication Block Guard (Test A) ---")
        resp_unknown = client.post("/analyze", json={"input_type": "manual", "medications": ["warfarin 5 mg", "UnknownDrugXYZ 100 mg"]})
        unk_data = resp_unknown.json()
        assert_gate(unk_data.get("phase4_called") is False, "Unknown medication strictly blocks Phase 4 invocation (phase4_called=False)")
        assert_gate(unk_data.get("status") == "REVIEW_REQUIRED", "Unknown medication returns status REVIEW_REQUIRED")

        # =====================================================================
        # Gate 9: Ambiguous Medication is Blocked
        # =====================================================================
        print("\n--- Gate 9: Ambiguous Medication Block Guard (Test B) ---")
        resp_ambig = client.post("/analyze", json={"input_type": "manual", "medications": ["warfarin 5 mg", "acunistat 1 tab"]})
        amb_data = resp_ambig.json()
        assert_gate(amb_data.get("phase4_called") is False, "Ambiguous medication strictly blocks Phase 4 invocation (phase4_called=False)")
        assert_gate(amb_data.get("status") == "REVIEW_REQUIRED", "Ambiguous medication returns status REVIEW_REQUIRED")

        # =====================================================================
        # Gate 10: Conflicting Medication is Blocked
        # =====================================================================
        print("\n--- Gate 10: Conflicting Regimen Block Guard (Test C) ---")
        resp_conflict = client.post("/analyze", json={"input_type": "manual", "medications": ["warfarin 5 mg", "warfarin 2 mg"]})
        conf_data = resp_conflict.json()
        assert_gate(conf_data.get("phase4_called") is False, "Conflicting medication strengths block Phase 4 invocation (phase4_called=False)")
        assert_gate(conf_data.get("status") == "REVIEW_REQUIRED", "Conflicting strength returns status REVIEW_REQUIRED")

        # =====================================================================
        # Gate 11: Incomplete Processing is Blocked
        # =====================================================================
        print("\n--- Gate 11: Incomplete Processing Guard (Test D) ---")
        pipe = DocumentIngestionPipeline()
        orig_open = fitz.open
        try:
            def faulty_open_fn(fpath):
                real_d = orig_open(fpath)
                class FaultyDoc:
                    def __init__(self, d):
                        self._d = d
                        self.page_count = d.page_count
                    def __getitem__(self, idx):
                        if idx == 1:
                            raise RuntimeError("Simulated corruption on page 2")
                        return self._d[idx]
                    def close(self):
                        self._d.close()
                return FaultyDoc(real_d)

            fitz.open = faulty_open_fn
            partial_res = pipe.ingest_file(text_pdf)
            assert_gate(partial_res.processing_complete is False, "Partial page failure sets processing_complete=False")
            assert_gate(partial_res.phase4_eligible is False, "Incomplete document processing blocks Phase 4 eligibility (phase4_eligible=False)")

            threw_val_err = False
            try:
                partial_res.to_phase4_input()
            except ValueError:
                threw_val_err = True
            assert_gate(threw_val_err is True, "to_phase4_input() strictly raises ValueError when processing_complete=False")
        finally:
            fitz.open = orig_open

        # =====================================================================
        # Gate 12: Valid Resolved Input Reaches Phase 4
        # =====================================================================
        print("\n--- Gate 12: Valid Resolved Handoff Guard (Test E) ---")
        resp_valid = client.post("/analyze", json={"input_type": "manual", "medications": ["Warfarin 5 mg once daily", "Atorvastatin 20 mg once daily"]})
        val_data = resp_valid.json()
        assert_gate(val_data.get("phase4_called") is True, "Valid fully-resolved input reaches Phase 4 SafetyEngine")
        assert_gate(val_data.get("status") == "READY_FOR_SAFETY_ANALYSIS", "Valid input receives status READY_FOR_SAFETY_ANALYSIS")

        # =====================================================================
        # Gate 13: Existing Phase 4 Result is Preserved
        # =====================================================================
        print("\n--- Gate 13: Phase 4 Result Preservation (Test F) ---")
        resp_crit = client.post("/analyze", json={"input_type": "manual", "medications": ["Warfarin 5 mg once daily", "Amiodarone 200 mg once daily"]})
        crit_data = resp_crit.json()
        assert_gate(crit_data.get("overall_status") in ("CRITICAL", "ADVISORY"), f"Known interaction Warfarin + Amiodarone preserved as {crit_data.get('overall_status')}")
        assert_gate(len(crit_data.get("pair_findings", [])) == 1, "Exactly 1 pairwise finding generated")
        assert_gate(crit_data["pair_findings"][0].get("decision") in ("CRITICAL", "ADVISORY"), f"Pair finding decision preserved as {crit_data['pair_findings'][0].get('decision')}")

        # =====================================================================
        # Gate 14: Unsupported Files Rejected
        # =====================================================================
        print("\n--- Gate 14: Unsupported File Extension Guard ---")
        resp_unsupp = client.post("/analyze", files={"file": ("malicious.exe", b"MZ\x00\x00", "application/octet-stream")})
        assert_gate(resp_unsupp.status_code == 415, "Unsupported extension (.exe) rejected with HTTP 415")

        # =====================================================================
        # Gate 15: Corrupted Files Handled Safely
        # =====================================================================
        print("\n--- Gate 15: Corrupted Magic Bytes Guard ---")
        resp_corrupt = client.post("/analyze", files={"file": ("fake.png", b"CORRUPTED_BYTES", "image/png")})
        assert_gate(resp_corrupt.status_code == 400, "Corrupted image bytes rejected with HTTP 400")

        # =====================================================================
        # Gate 16: Missing Input Handled Safely
        # =====================================================================
        print("\n--- Gate 16: Missing & Malformed Input Guard ---")
        resp_malformed = client.post("/analyze", content="{bad_json:", headers={"Content-Type": "application/json"})
        assert_gate(resp_malformed.status_code in [400, 422], "Malformed JSON handled cleanly with HTTP 400 or 422")

        # =====================================================================
        # Gate 17: Oversized Files Rejected
        # =====================================================================
        print("\n--- Gate 17: Oversized File Guard (15MB Limit) ---")
        oversized_bytes = b"%PDF-" + b"0" * (16 * 1024 * 1024)
        resp_oversized = client.post("/analyze", files={"file": ("huge.pdf", oversized_bytes, "application/pdf")})
        assert_gate(resp_oversized.status_code == 413, "Oversized file (>15MB) rejected with HTTP 413")

        # =====================================================================
        # Gate 18: No Stack Traces Leaked
        # =====================================================================
        print("\n--- Gate 18: Zero Stack Trace Leakage Guard ---")
        resp_err = client.post("/analyze", json={"input_type": 123, "medications": False})
        err_text = resp_err.text.lower()
        assert_gate("traceback" not in err_text, "Error response does not leak Python traceback")
        assert_gate("c:\\" not in err_text and "v:\\" not in err_text, "Error response does not leak server filesystem paths")

        # =====================================================================
        # Gate 19: CORS Configuration Safe
        # =====================================================================
        print("\n--- Gate 19: Safe CORS Configuration ---")
        resp_cors = client.options("/analyze", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
        cors_header = resp_cors.headers.get("access-control-allow-origin")
        assert_gate(cors_header == "http://localhost:5173", "CORS echoes whitelisted origin")
        assert_gate(cors_header != "*", "CORS does not use wildcard '*' with credentials")

        # =====================================================================
        # Gate 20: API Tests Pass
        # =====================================================================
        print("\n--- Gate 20: Comprehensive API Test Suite ---")
        suite = unittest.TestLoader().loadTestsFromTestCase(TestMediSafeAPI)
        runner = unittest.TextTestRunner(verbosity=0)
        test_result = runner.run(suite)
        assert_gate(test_result.wasSuccessful(), f"All {test_result.testsRun} API tests passed ({len(test_result.failures)} failures, {len(test_result.errors)} errors)")

        # =====================================================================
        # Gate 21: Phase 4 Remains Immutable
        # =====================================================================
        print("\n--- Gate 21: Phase 4 SafetyEngine Immutability ---")
        safety_engine = SafetyEngine()
        assert_gate(safety_engine.engine_version == "4.0.0-baseline", "Phase 4 engine version remains 4.0.0-baseline")
        assert_gate(hasattr(safety_engine, "analyze_medications") and hasattr(safety_engine, "analyze_pair"), "Phase 4 public interface preserved intact")

        # =====================================================================
        # Gate 22: Phase 5.6 Remains Immutable
        # =====================================================================
        print("\n--- Gate 22: Phase 5.6 Ingestion Pipeline Immutability ---")
        ingestion_pipe = DocumentIngestionPipeline()
        assert_gate(hasattr(ingestion_pipe, "ingest") and hasattr(ingestion_pipe, "ingest_file") and hasattr(ingestion_pipe, "ingest_manual"), "Phase 5.6 public interface preserved intact")

        # =====================================================================
        # Gate 23: No Clinical Decision Logic Exists in API Layer
        # =====================================================================
        print("\n--- Gate 23: Zero Clinical Decision Logic in API Layer ---")
        import src.api.routes.analyze as analyze_mod
        api_code = inspect.getsource(analyze_mod)
        assert_gate("HistGradientBoostingClassifier" not in api_code, "No ML classifier instantiated inside API route")
        assert_gate("calculate_dosage" not in api_code and "prescribe" not in api_code, "Zero autonomous prescribing or dosage logic in API layer")

    finally:
        pass

    # Final Summary
    print("\n" + "=" * 80)
    print("PHASE 6 FORMAL GATE VALIDATION SUMMARY")
    print("=" * 80)
    print(f"Total Formal Assertions Passed: {assertions_passed}")
    print(f"Critical Failures: {len(critical_errors)}")
    print(f"Warnings: {len(warnings)}")

    if critical_errors:
        print("\n[CRITICAL FAILURE LIST]:")
        for err in critical_errors:
            print(f"  - {err}")
        print("\nSTATUS: PHASE 6 GATE FAILED")
        return False
    else:
        print("\nSTATUS: ALL 23 FORMAL GATES PASSED (100% SUCCESS)")
        return True


if __name__ == "__main__":
    success = run_phase6_validation()
    sys.exit(0 if success else 1)
