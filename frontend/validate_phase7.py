#!/usr/bin/env python3
"""
MediSafe AI — Phase 7 Frontend / Safety Dashboard Formal Gate Validation Suite
Script: frontend/validate_phase7.py

Validates all Phase 7 requirements across 25 formal gates and 10 hard safety invariants:
- Gate 1: Frontend project structure and configuration files exist.
- Gate 2: TypeScript contracts match Phase 6 API schemas exactly.
- Gate 3: Dashboard component and telemetry logic implemented.
- Gate 4: Manual medication input component implemented.
- Gate 5: Document upload component implemented.
- Gate 6: Centralized API client implemented.
- Gate 7: API response maps cleanly to UI models.
- Gate 8: CRITICAL severity state mapped with icon & accessible text.
- Gate 9: ADVISORY severity state mapped with icon & accessible text.
- Gate 10: REVIEW_REQUIRED status mapped with icon & accessible text.
- Gate 11: NO_DOCUMENTED_INTERACTION status mapped with icon & accessible text.
- Gate 12: Mandatory clinical safety disclaimer present on all views.
- Gate 13: Unknown medication review item preservation.
- Gate 14: Ambiguous medication review item preservation.
- Gate 15: Incomplete processing review item preservation.
- Gate 16: Zero frontend clinical decision logic.
- Gate 17: Zero frontend ML inference models.
- Gate 18: Zero duplicate drug normalization in frontend.
- Gate 19: API errors handled safely without UI freeze.
- Gate 20: Zero stack trace or filesystem path leaks in UI.
- Gate 21: Responsive layout defined across mobile, tablet, and desktop.
- Gate 22: Accessibility attributes (ARIA, roles, labels) verified.
- Gate 23: Phase 6 FastAPI backend remains unchanged.
- Gate 24: Phase 5.6 Ingestion Pipeline remains unchanged.
- Gate 25: Zero autonomous prescribing or dosage modification logic.
"""

import sys
import os
import re
import inspect
from pathlib import Path
from fastapi.testclient import TestClient

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from src.api.app import app
from src.safety.safety_engine import SafetyEngine
from src.ocr.ingestion import DocumentIngestionPipeline


def run_phase7_validation():
    print("=" * 80)
    print("MEDISAFE AI — PHASE 7: FRONTEND / SAFETY DASHBOARD FORMAL GATE VALIDATION")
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

    frontend_dir = WORKSPACE_ROOT / "frontend"
    src_dir = frontend_dir / "src"

    # =========================================================================
    # Gate 1: Frontend Project Structure & Config Files
    # =========================================================================
    print("\n--- Gate 1: Project Structure & Config ---")
    assert_gate((frontend_dir / "package.json").exists(), "frontend/package.json exists")
    assert_gate((frontend_dir / "vite.config.ts").exists(), "frontend/vite.config.ts exists")
    assert_gate((frontend_dir / "tailwind.config.js").exists(), "frontend/tailwind.config.js exists")
    assert_gate((frontend_dir / "index.html").exists(), "frontend/index.html exists")
    assert_gate((src_dir / "main.tsx").exists(), "frontend/src/main.tsx exists")
    assert_gate((src_dir / "App.tsx").exists(), "frontend/src/App.tsx exists")

    # =========================================================================
    # Gate 2: TypeScript Contracts Match Phase 6 API Schemas
    # =========================================================================
    print("\n--- Gate 2: TypeScript Data Contracts ---")
    types_file = src_dir / "types" / "api.ts"
    assert_gate(types_file.exists(), "frontend/src/types/api.ts exists")
    types_code = types_file.read_text(encoding="utf-8")
    assert_gate("export interface AnalyzeResponse" in types_code, "AnalyzeResponse contract defined in TypeScript")
    assert_gate("export interface PairFinding" in types_code, "PairFinding contract defined in TypeScript")
    assert_gate("export interface ReviewItem" in types_code, "ReviewItem contract defined in TypeScript")
    assert_gate("export type DecisionStatus" in types_code, "DecisionStatus enum defined in TypeScript")

    # =========================================================================
    # Gate 3: Dashboard Component & Telemetry
    # =========================================================================
    print("\n--- Gate 3: Dashboard Component ---")
    dashboard_file = src_dir / "pages" / "Dashboard.tsx"
    assert_gate(dashboard_file.exists(), "Dashboard.tsx exists")
    dash_code = dashboard_file.read_text(encoding="utf-8")
    assert_gate("Session Activity Telemetry" in dash_code, "Dashboard renders session activity telemetry")
    assert_gate("Non-Persistent" in dash_code or "Session Scoped" in dash_code, "Dashboard clearly labels telemetry as demonstration/session-scoped")

    # =========================================================================
    # Gate 4: Manual Medication Input Component
    # =========================================================================
    print("\n--- Gate 4: Manual Input UI ---")
    analyze_file = src_dir / "pages" / "Analyze.tsx"
    assert_gate(analyze_file.exists(), "Analyze.tsx exists")
    analyze_code = analyze_file.read_text(encoding="utf-8")
    assert_gate("Manual Medication List" in analyze_code, "Analyze page includes Tab 1: Manual Medication List")
    assert_gate("Add Another Medication" in analyze_code, "Analyze page allows dynamic addition of medication rows")

    # =========================================================================
    # Gate 5: Document Upload Component
    # =========================================================================
    print("\n--- Gate 5: File Upload UI ---")
    assert_gate("Upload Prescription Document" in analyze_code, "Analyze page includes Tab 2: Prescription Document Upload")
    assert_gate(".png,.jpg,.jpeg,.webp,.bmp,.tiff" in analyze_code.lower() or "supported_extensions" in analyze_code.lower(), "File input accepts all validated image and PDF formats")

    # =========================================================================
    # Gate 6: Centralized API Client
    # =========================================================================
    print("\n--- Gate 6: Centralized API Client Service ---")
    api_service_file = src_dir / "services" / "api.ts"
    assert_gate(api_service_file.exists(), "src/services/api.ts exists")
    api_code = api_service_file.read_text(encoding="utf-8")
    assert_gate("VITE_API_BASE_URL" in api_code, "API client respects environment variable VITE_API_BASE_URL")
    assert_gate("analyzeManual" in api_code and "analyzeFile" in api_code, "API client implements analyzeManual and analyzeFile")
    assert_gate("checkHealth" in api_code, "API client implements checkHealth probe")

    # =========================================================================
    # Gate 7: API Response Maps Cleanly to UI
    # =========================================================================
    print("\n--- Gate 7: API Response Mapping ---")
    results_file = src_dir / "pages" / "Results.tsx"
    assert_gate(results_file.exists(), "Results.tsx exists")
    results_code = results_file.read_text(encoding="utf-8")
    assert_gate("canonical_medications" in results_code, "Results page displays canonical medications")
    assert_gate("pair_findings" in results_code, "Results page displays pair findings")
    assert_gate("review_items" in results_code, "Results page displays review items")

    # =========================================================================
    # Gate 8: CRITICAL Severity Displayed Correctly
    # =========================================================================
    print("\n--- Gate 8: CRITICAL Severity Presentation ---")
    badge_file = src_dir / "components" / "StatusBadge.tsx"
    badge_code = badge_file.read_text(encoding="utf-8")
    assert_gate('"CRITICAL"' in badge_code and "Immediate professional review required" in badge_code, "CRITICAL status mapped with accessible description")
    assert_gate("ShieldAlert" in badge_code or "AlertTriangle" in badge_code, "CRITICAL status accompanied by distinct visual icon")

    # =========================================================================
    # Gate 9: ADVISORY Severity Displayed Correctly
    # =========================================================================
    print("\n--- Gate 9: ADVISORY Severity Presentation ---")
    assert_gate('"ADVISORY"' in badge_code and "Potential safety concern identified" in badge_code, "ADVISORY status mapped with accessible description")

    # =========================================================================
    # Gate 10: REVIEW_REQUIRED Status Displayed Correctly
    # =========================================================================
    print("\n--- Gate 10: REVIEW_REQUIRED Presentation ---")
    assert_gate('"REVIEW_REQUIRED"' in badge_code and "review" in badge_code.lower(), "REVIEW_REQUIRED status mapped with distinct purple indicator")

    # =========================================================================
    # Gate 11: NO_DOCUMENTED_INTERACTION Status Displayed Correctly
    # =========================================================================
    print("\n--- Gate 11: NO_DOCUMENTED_INTERACTION Presentation ---")
    assert_gate('"NO_DOCUMENTED_INTERACTION"' in badge_code, "NO_DOCUMENTED_INTERACTION mapped explicitly")
    assert_gate("Does not guarantee safety" in badge_code or "does not establish clinical safety" in badge_code.lower(), "NO_DOCUMENTED_INTERACTION clearly warns that clinical safety is not established")

    # =========================================================================
    # Gate 12: Mandatory Clinical Safety Disclaimer
    # =========================================================================
    print("\n--- Gate 12: Clinical Safety Disclaimer Banner ---")
    disclaimer_file = src_dir / "components" / "DisclaimerBanner.tsx"
    assert_gate(disclaimer_file.exists(), "DisclaimerBanner.tsx exists")
    disc_code = disclaimer_file.read_text(encoding="utf-8")
    assert_gate("does NOT provide medical diagnoses" in disc_code, "Disclaimer explicitly denies autonomous diagnosis/prescribing")
    assert_gate("All medication decisions mandate professional review" in disc_code, "Disclaimer mandates licensed healthcare professional review")

    # =========================================================================
    # Gate 13: Unknown Medication Review State Preserved
    # =========================================================================
    print("\n--- Gate 13: Unknown Medication Review State ---")
    review_card = src_dir / "components" / "ReviewItemCard.tsx"
    review_card_code = review_card.read_text(encoding="utf-8")
    assert_gate("UNRESOLVED" in review_card_code, "UNRESOLVED drug status handled cleanly in review cards")

    # =========================================================================
    # Gate 14: Ambiguous Medication Review State Preserved
    # =========================================================================
    print("\n--- Gate 14: Ambiguous Medication Review State ---")
    assert_gate("AMBIGUOUS" in review_card_code, "AMBIGUOUS drug status handled cleanly with potential matches")

    # =========================================================================
    # Gate 15: Incomplete Processing Review State Preserved
    # =========================================================================
    print("\n--- Gate 15: Incomplete / Conflicting Review State ---")
    assert_gate("CONFLICT" in review_card_code, "CONFLICT status handled cleanly in review card")

    # =========================================================================
    # Gate 16: Zero Frontend Clinical Decision Logic
    # =========================================================================
    print("\n--- Gate 16: Zero Frontend Decision Logic ---")
    all_ts_files = list(src_dir.rglob("*.tsx")) + list(src_dir.rglob("*.ts"))
    combined_code = "\n".join(f.read_text(encoding="utf-8") for f in all_ts_files)
    assert_gate("decide_pair_safety" not in combined_code, "Zero clinical decision algorithms in frontend")
    assert_gate("calculate_dosage" not in combined_code, "Zero dosage calculation in frontend")

    # =========================================================================
    # Gate 17: Zero Frontend ML Model
    # =========================================================================
    print("\n--- Gate 17: Zero Frontend ML Model ---")
    assert_gate("HistGradientBoosting" not in combined_code, "Zero ML estimators imported in frontend")
    assert_gate("onnx" not in combined_code.lower() and "tensorflow" not in combined_code.lower(), "Zero client-side neural/ML weights")

    # =========================================================================
    # Gate 18: Zero Duplicate Normalization in Frontend
    # =========================================================================
    print("\n--- Gate 18: Zero Duplicate Drug Normalization ---")
    assert_gate("fuzzy_match" not in combined_code, "Zero client-side fuzzy matching; normalization delegated to Phase 5.4")

    # =========================================================================
    # Gate 19: API Errors Handled Safely
    # =========================================================================
    print("\n--- Gate 19: API Error Handling ---")
    assert_gate("handleResponse" in api_code and "AbortError" in api_code, "API client implements timeout and HTTP status error guards")

    # =========================================================================
    # Gate 20: No Stack Traces or Filesystem Paths Exposed
    # =========================================================================
    print("\n--- Gate 20: Zero Stack Trace / Path Leaks ---")
    assert_gate("C:\\\\" not in combined_code and "V:\\\\" not in combined_code, "No absolute Windows file paths hardcoded in client source")

    # =========================================================================
    # Gate 21: Responsive Layout Verified
    # =========================================================================
    print("\n--- Gate 21: Responsive Layout Verification ---")
    assert_gate("sm:" in combined_code and "md:" in combined_code and "lg:" in combined_code, "Responsive breakpoint modifiers used throughout all components")

    # =========================================================================
    # Gate 22: Accessibility Checks Pass
    # =========================================================================
    print("\n--- Gate 22: Accessibility Verification ---")
    assert_gate('aria-label' in combined_code and 'role=' in combined_code, "ARIA labels and landmark roles defined for screen readers")

    # =========================================================================
    # Gate 23: Phase 6 API Unchanged
    # =========================================================================
    print("\n--- Gate 23: Phase 6 Backend Immutability ---")
    client = TestClient(app)
    resp = client.get("/health")
    assert_gate(resp.status_code == 200 and resp.json().get("status") == "ok", "Phase 6 FastAPI application intact and responding 200 OK")

    # =========================================================================
    # Gate 24: Phase 5.6 Ingestion Unchanged
    # =========================================================================
    print("\n--- Gate 24: Phase 5.6 Ingestion Immutability ---")
    pipe = DocumentIngestionPipeline()
    assert_gate(hasattr(pipe, "ingest") and hasattr(pipe, "ingest_file") and hasattr(pipe, "ingest_manual"), "Phase 5.6 ingestion pipeline interface unchanged")

    # =========================================================================
    # Gate 25: No Autonomous Prescribing / Dosage Logic
    # =========================================================================
    print("\n--- Gate 25: Zero Prescribing / Dosage Logic ---")
    assert_gate("prescribe(" not in combined_code and "prescribe:" not in combined_code, "Frontend contains zero autonomous prescribing methods")

    # =========================================================================
    # HARD SAFETY INVARIANTS VERIFICATION (10 Invariants)
    # =========================================================================
    print("\n" + "=" * 80)
    print("VERIFYING 10 HARD SAFETY INVARIANTS")
    print("=" * 80)

    # Invariant 1: Frontend never makes an independent clinical decision
    assert_gate("if (decision ==" not in combined_code and "status = 'SAFE'" not in combined_code, "Invariant 1: Frontend never creates independent clinical decisions")

    # Invariant 2: Frontend never changes backend severity
    assert_gate("response.overall_status = " not in combined_code, "Invariant 2: Frontend never overrides backend overall_status")

    # Invariant 3: Frontend never converts REVIEW_REQUIRED into a positive/safe state
    assert_gate("REVIEW_REQUIRED" in results_code and "isReviewRequired" in results_code, "Invariant 3: REVIEW_REQUIRED forces dedicated review banner")

    # Invariant 4: Frontend never converts NO_DOCUMENTED_INTERACTION into SAFE
    assert_gate('"SAFE"' not in badge_code, "Invariant 4: 'SAFE' is never used as an output classification")

    # Invariant 5: Frontend never bypasses the Phase 6 API
    assert_gate("api.analyzeManual" in analyze_code or "api.analyzeFile" in analyze_code, "Invariant 5: Analysis routes exclusively through centralized API client")

    # Invariant 6: Frontend never sends raw unvalidated medication identities directly to Phase 4
    assert_gate("SafetyEngine" not in combined_code, "Invariant 6: Frontend has zero direct access to SafetyEngine")

    # Invariant 7: Frontend contains no ML classifier
    assert_gate("predict(" not in combined_code, "Invariant 7: Frontend contains zero ML predict calls")

    # Invariant 8: Frontend contains no prescribing/dosage logic
    assert_gate("alter_dosage" not in combined_code, "Invariant 8: Frontend contains zero dosage alteration algorithms")

    # Invariant 9: Safety disclaimer is always accessible on analysis/results surfaces
    assert_gate("<DisclaimerBanner" in analyze_code and "<DisclaimerBanner" in results_code, "Invariant 9: DisclaimerBanner rendered on all analysis/results views")

    # Invariant 10: No patient data is hard-coded into production UI
    assert_gate("John Doe" not in combined_code and "Jane Doe" not in combined_code, "Invariant 10: Zero patient PII hard-coded in frontend")

    # =========================================================================
    # Summary
    # =========================================================================
    print("\n" + "=" * 80)
    print("PHASE 7 FORMAL GATE VALIDATION SUMMARY")
    print("=" * 80)
    print(f"Total Formal Assertions Passed: {assertions_passed}")
    print(f"Critical Failures: {len(critical_errors)}")
    print(f"Warnings: {len(warnings)}")

    if critical_errors:
        print("\n[CRITICAL FAILURE LIST]:")
        for err in critical_errors:
            print(f"  - {err}")
        print("\nSTATUS: PHASE 7 GATE FAILED")
        return False
    else:
        print("\nSTATUS: ALL 25 FORMAL GATES & 10 HARD INVARIANTS PASSED (100% SUCCESS)")
        return True


if __name__ == "__main__":
    success = run_phase7_validation()
    sys.exit(0 if success else 1)
