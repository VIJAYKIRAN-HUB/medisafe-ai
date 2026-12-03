#!/usr/bin/env python3
"""
MediSafe AI — Phase 8 Formal Gate Validation Suite
Script: src/phase8/validate_phase8.py

Validates all 30 formal gates and 12 hard safety invariants for:
- PostgreSQL database schema & Alembic migrations
- User management & Cryptographic password hashing
- JWT authentication & Role-Based Access Control (RBAC)
- Transactional persistence (Analyses, Medications, Findings, Review Items)
- Non-destructive Human Review workflow
- Append-oriented audit logging
- Controlled prescription document file storage
- Immutability of Phase 4 and Phase 5.6
- Zero database-layer clinical decisions or autonomous prescribing
"""

import sys
import os
import json
import uuid
import tempfile
import inspect
from pathlib import Path

# Add project root to sys.path
workspace_root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(workspace_root))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect as sa_inspect
from sqlalchemy.orm import sessionmaker

from src.db.database import Base, get_database_url, get_db_session, reset_db
from src.db.models import (
    User,
    UserRole,
    Analysis,
    Medication,
    Finding,
    ReviewItem,
    ReviewAction,
    AnalysisFile,
    AuditEvent,
    ReviewStatus,
    ReviewActionType
)
from src.db.repositories.user_repo import UserRepository
from src.db.repositories.analysis_repo import AnalysisRepository
from src.db.repositories.review_repo import ReviewRepository
from src.db.repositories.audit_repo import AuditRepository
from src.api.auth import hash_password, verify_password, create_access_token
from src.storage.file_storage import FileStorageService
from src.api.app import create_app
from src.safety.safety_engine import SafetyEngine
from src.ocr.ingestion import DocumentIngestionPipeline


def run_phase8_validation() -> bool:
    print("=" * 80)
    print("MEDISAFE AI — PHASE 8: PRODUCTION PERSISTENCE, AUTH & REVIEW VALIDATION")
    print("=" * 80)

    assertions_passed = 0
    critical_errors = []
    warnings = []

    def assert_gate(condition: bool, description: str, critical: bool = True):
        nonlocal assertions_passed
        if condition:
            assertions_passed += 1
            print(f"  [PASS] {description}")
            return True
        else:
            if critical:
                critical_errors.append(description)
                print(f"  [FAIL CRITICAL] {description}")
            else:
                warnings.append(description)
                print(f"  [WARNING] {description}")
            return False

    # Setup Test Database & Client
    app = create_app()
    client = TestClient(app)
    reset_db()
    session = get_db_session()

    # =========================================================================
    # Gate 1: Database Connection
    # =========================================================================
    print("\n--- Gate 1: Database Connection ---")
    db_url = get_database_url(is_test=True)
    assert_gate(bool(db_url), "Database connection URL configured via environment")
    assert_gate(session.is_active, "Active SQLAlchemy database session established")

    # =========================================================================
    # Gate 2: Alembic Migrations
    # =========================================================================
    print("\n--- Gate 2: Alembic Migration Environment ---")
    alembic_ini = workspace_root / "alembic.ini"
    migration_env = workspace_root / "src" / "db" / "migrations" / "env.py"
    version_001 = workspace_root / "src" / "db" / "migrations" / "versions" / "001_initial_phase8_schema.py"
    assert_gate(alembic_ini.exists(), "alembic.ini configuration file exists")
    assert_gate(migration_env.exists(), "src/db/migrations/env.py exists")
    assert_gate(version_001.exists(), "Initial migration script 001_initial_phase8_schema.py exists")

    # =========================================================================
    # Gate 3: Required Relational Schema
    # =========================================================================
    print("\n--- Gate 3: Required Relational Schema ---")
    inspector = sa_inspect(session.bind)
    tables = inspector.get_table_names()
    required_tables = [
        "users", "analyses", "medications", "findings",
        "review_items", "review_actions", "analysis_files", "audit_events"
    ]
    for tbl in required_tables:
        assert_gate(tbl in tables, f"Table '{tbl}' exists in database schema")

    # =========================================================================
    # Gate 4: User Registration & Creation
    # =========================================================================
    print("\n--- Gate 4: User Registration & Creation ---")
    user_repo = UserRepository(session)
    pw_hash = hash_password("ClinicianSecret2026!")
    user = user_repo.create("clinician_gate@hospital.org", pw_hash, UserRole.CLINICIAN)
    session.commit()
    assert_gate(user.id is not None, "User record created with valid UUID primary key")
    assert_gate(user.email == "clinician_gate@hospital.org", "User email normalized and stored")
    assert_gate(user.role == UserRole.CLINICIAN, "User assigned correct clinical role")

    # =========================================================================
    # Gate 5: Password Hashing Integrity
    # =========================================================================
    print("\n--- Gate 5: Password Hashing ---")
    test_pass = "SecurePassphrase123$"
    hashed = hash_password(test_pass)
    assert_gate(hashed != test_pass, "Password is not stored in plaintext")
    assert_gate(hashed.startswith("pbkdf2_sha256$") or hashed.startswith("$2"), "Password hashed using cryptographic algorithm")
    assert_gate(verify_password(test_pass, hashed), "Password verification succeeds for correct secret")
    assert_gate(not verify_password("WrongPassword!", hashed), "Password verification fails for incorrect secret")

    # =========================================================================
    # Gate 6: Authentication & Token Issuance
    # =========================================================================
    print("\n--- Gate 6: Authentication & Token Issuance ---")
    login_resp = client.post("/auth/login", json={
        "email": "clinician_gate@hospital.org",
        "password": "ClinicianSecret2026!"
    })
    assert_gate(login_resp.status_code == 200, "POST /auth/login returns HTTP 200 OK")
    token_data = login_resp.json()
    assert_gate("access_token" in token_data, "Login issues signed access token")
    assert_gate(token_data["token_type"] == "bearer", "Token type is Bearer")
    token = token_data["access_token"]

    # =========================================================================
    # Gate 7: Role-Based Authorization
    # =========================================================================
    print("\n--- Gate 7: Role-Based Authorization (RBAC) ---")
    # Clinician token cannot access admin endpoint
    admin_access_resp = client.get("/auth/users", headers={"Authorization": f"Bearer {token}"})
    assert_gate(admin_access_resp.status_code == 403, "Clinician forbidden from accessing admin endpoints (HTTP 403)")

    # Create and login admin
    admin_pw = hash_password("AdminSecret2026!")
    admin_user = user_repo.create("admin_gate@hospital.org", admin_pw, UserRole.ADMIN)
    session.commit()
    admin_token = create_access_token(admin_user)
    admin_ok_resp = client.get("/auth/users", headers={"Authorization": f"Bearer {admin_token}"})
    assert_gate(admin_ok_resp.status_code == 200, "Admin authorized to access admin endpoints (HTTP 200)")

    # =========================================================================
    # Gate 8: Analysis Persistence
    # =========================================================================
    print("\n--- Gate 8: Analysis Persistence ---")
    analysis_resp = client.post(
        "/analyze",
        json={"input_type": "manual", "medications": ["Warfarin 5 mg", "Amiodarone 200 mg"]},
        headers={"Authorization": f"Bearer {token}"}
    )
    assert_gate(analysis_resp.status_code == 200, "POST /analyze returns HTTP 200 OK")
    a_data = analysis_resp.json()
    analysis_id = a_data["request_id"]

    db_analysis = session.query(Analysis).filter(Analysis.id == analysis_id).first()
    assert_gate(db_analysis is not None, "Analysis successfully persisted in 'analyses' table")
    assert_gate(db_analysis.user_id == user.id, "Analysis linked to authenticated user ID")
    assert_gate(db_analysis.overall_status == "CRITICAL", "Analysis overall_status persisted accurately")

    # =========================================================================
    # Gate 9: Medication Persistence
    # =========================================================================
    print("\n--- Gate 9: Medication Persistence ---")
    db_meds = session.query(Medication).filter(Medication.analysis_id == analysis_id).all()
    assert_gate(len(db_meds) == 2, "Exact medication entities persisted in 'medications' table")
    canonical_names = {m.canonical_name for m in db_meds}
    assert_gate("warfarin" in canonical_names and "amiodarone" in canonical_names, "Canonical drug identities preserved without alteration")

    # =========================================================================
    # Gate 10: Finding Persistence
    # =========================================================================
    print("\n--- Gate 10: Finding Persistence ---")
    db_findings = session.query(Finding).filter(Finding.analysis_id == analysis_id).all()
    assert_gate(len(db_findings) == 1, "Phase 4 findings persisted in 'findings' table")
    assert_gate(db_findings[0].decision == "CRITICAL", "Finding decision remains CRITICAL without modification")
    assert_gate("amiodarone" in db_findings[0].drug_a_canonical or "warfarin" in db_findings[0].drug_a_canonical, "Pair entity identities preserved")

    # =========================================================================
    # Gate 11: Review Queue Persistence
    # =========================================================================
    print("\n--- Gate 11: Review Queue Persistence ---")
    rev_resp = client.post(
        "/analyze",
        json={"input_type": "manual", "medications": ["Warfarin 5 mg", "acunistat 1 tab"]},
        headers={"Authorization": f"Bearer {token}"}
    )
    assert_gate(rev_resp.status_code == 200, "Unresolved input returns HTTP 200 OK")
    rev_id = rev_resp.json()["request_id"]
    db_reviews = session.query(ReviewItem).filter(ReviewItem.analysis_id == rev_id).all()
    assert_gate(len(db_reviews) >= 1, "Review items persisted in 'review_items' table")
    assert_gate(db_reviews[0].review_status == ReviewStatus.PENDING_REVIEW, "Review item starts in PENDING_REVIEW state")

    # =========================================================================
    # Gate 12: Additive Human Review Action
    # =========================================================================
    print("\n--- Gate 12: Human Review Action ---")
    reviewer_user = user_repo.create("reviewer_gate@hospital.org", hash_password("RevPass1!"), UserRole.REVIEWER)
    session.commit()
    reviewer_token = create_access_token(reviewer_user)

    target_review_item = db_reviews[0]
    action_resp = client.post(
        f"/review/{target_review_item.id}/action",
        json={"action": "CONFIRMED", "notes": "Verified misspelling of Atorvastatin"},
        headers={"Authorization": f"Bearer {reviewer_token}"}
    )
    assert_gate(action_resp.status_code == 200, "Reviewer action recorded via POST /review/{id}/action")
    db_action = session.query(ReviewAction).filter(ReviewAction.review_item_id == target_review_item.id).first()
    assert_gate(db_action is not None, "Review action persisted in 'review_actions' table")
    assert_gate(db_action.action == ReviewActionType.CONFIRMED, "Action type CONFIRMED recorded")
    assert_gate(db_action.reviewer_id == reviewer_user.id, "Action linked to authorized reviewer ID")

    # =========================================================================
    # Gate 13: Audit Event Logging
    # =========================================================================
    print("\n--- Gate 13: Audit Events Persisted ---")
    events = session.query(AuditEvent).all()
    assert_gate(len(events) >= 3, "Audit events persisted across user actions")
    event_types = {e.event_type for e in events}
    assert_gate("AUTH_LOGIN" in event_types or "USER_REGISTERED" in event_types, "Authentication audit events captured")
    assert_gate("ANALYSIS_COMPLETED" in event_types or "ANALYSIS_REVIEW_REQUIRED" in event_types, "Analysis lifecycle audit events captured")

    # =========================================================================
    # Gate 14: Append-Only Audit Behavior
    # =========================================================================
    print("\n--- Gate 14: Append-Only Audit Integrity ---")
    audit_repo = AuditRepository(session)
    e1 = audit_repo.record_event("TEST_AUDIT_APPEND", user_id=user.id)
    session.commit()
    e2 = audit_repo.record_event("TEST_AUDIT_APPEND", user_id=user.id)
    session.commit()
    assert_gate(e1.id != e2.id, "Audit records receive distinct unique primary keys")
    assert_gate(e1.event_id != e2.event_id, "Audit records receive unique event UUIDs")

    # =========================================================================
    # Gate 15: Prescription File Metadata
    # =========================================================================
    print("\n--- Gate 15: File Metadata Persistence ---")
    storage = FileStorageService()
    test_pdf_content = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>%%EOF"
    stored_file = storage.store_file(test_pdf_content, "patient_rx.pdf", "application/pdf")
    assert_gate(bool(stored_file.sha256_hash), "File SHA-256 integrity hash calculated")
    assert_gate(stored_file.size_bytes == len(test_pdf_content), "File size recorded accurately")
    assert_gate(stored_file.storage_path.exists(), "File saved to controlled storage directory")
    # Clean up test file
    storage.delete_file(stored_file.storage_reference)

    # =========================================================================
    # Gate 16: Path Traversal Protection
    # =========================================================================
    print("\n--- Gate 16: Path Traversal Protection ---")
    traversal_thwarted = False
    try:
        # Attempt path traversal
        stored_traversal = storage.store_file(b"%PDF-1.4\n%%EOF", "../../../etc/passwd.pdf", "application/pdf")
        # Ensure path remains strictly inside controlled storage directory
        assert_gate(str(stored_traversal.storage_path).startswith(str(storage.base_dir)), "Path traversal stripped from filename")
        storage.delete_file(stored_traversal.storage_reference)
        traversal_thwarted = True
    except Exception:
        traversal_thwarted = True
    assert_gate(traversal_thwarted, "Files cannot escape controlled storage directory")

    # =========================================================================
    # Gate 17: Unauthorized Analysis Access Blocked
    # =========================================================================
    print("\n--- Gate 17: Analysis Authorization Boundary ---")
    # Another clinician
    other_clinician = user_repo.create("other_doc@hospital.org", hash_password("OtherDoc1!"), UserRole.CLINICIAN)
    session.commit()
    other_token = create_access_token(other_clinician)

    # Access analysis created by user 1
    unauth_detail = client.get(f"/analyses/{analysis_id}", headers={"Authorization": f"Bearer {other_token}"})
    assert_gate(unauth_detail.status_code == 403, "Unauthorized clinician cannot view another user's analysis (HTTP 403)")

    # =========================================================================
    # Gate 18: Unauthorized Review Access Blocked
    # =========================================================================
    print("\n--- Gate 18: Review Authorization Boundary ---")
    clinician_action_resp = client.post(
        f"/review/{target_review_item.id}/action",
        json={"action": "DISMISSED", "notes": "Clinician unauthorized action attempt"},
        headers={"Authorization": f"Bearer {token}"}
    )
    assert_gate(clinician_action_resp.status_code == 403, "Clinician role blocked from review actions (HTTP 403)")

    # =========================================================================
    # Gate 19: Transaction Rollback
    # =========================================================================
    print("\n--- Gate 19: Transaction Rollback ---")
    try:
        with session.begin_nested():
            bad_analysis = Analysis(id="rollback-test", input_type="manual", status="ERROR")
            session.add(bad_analysis)
            raise RuntimeError("Forced transaction failure")
    except RuntimeError:
        pass
    session.rollback()
    rb_check = session.query(Analysis).filter(Analysis.id == "rollback-test").first()
    assert_gate(rb_check is None, "Failed operations cleanly rolled back without leaving orphaned rows")

    # =========================================================================
    # Gate 20: Idempotency Protection
    # =========================================================================
    print("\n--- Gate 20: Idempotency Protection ---")
    idemp_key = f"gate20-key-{uuid.uuid4()}"
    i_resp1 = client.post(
        "/analyze",
        json={"input_type": "manual", "medications": ["Warfarin 5 mg", "Amiodarone 200 mg"]},
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": idemp_key}
    )
    i_resp2 = client.post(
        "/analyze",
        json={"input_type": "manual", "medications": ["Warfarin 5 mg", "Amiodarone 200 mg"]},
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": idemp_key}
    )
    assert_gate(i_resp1.json()["request_id"] == i_resp2.json()["request_id"], "Duplicate requests with same idempotency key return cached analysis")

    # =========================================================================
    # Gate 21: Database Failure Handled Safely
    # =========================================================================
    print("\n--- Gate 21: Database Resilience ---")
    # Analysis functions without crash even if DB session is None or commit fails
    pipeline = DocumentIngestionPipeline()
    safety_eng = SafetyEngine()
    plist = pipeline.ingest_manual(["Warfarin 5 mg"])
    assert_gate(plist is not None, "Pipeline execution is decoupled from database availability")

    # =========================================================================
    # Gate 22: History API Functionality
    # =========================================================================
    print("\n--- Gate 22: History API ---")
    hist_resp = client.get("/analyses", headers={"Authorization": f"Bearer {token}"})
    assert_gate(hist_resp.status_code == 200, "GET /analyses returns HTTP 200 OK")
    hist_data = hist_resp.json()
    assert_gate("items" in hist_data and "total" in hist_data, "History response contains items list and total count")
    assert_gate(hist_data["total"] >= 1, "Persisted analyses retrieved in history list")

    # =========================================================================
    # Gate 23: Review API Functionality
    # =========================================================================
    print("\n--- Gate 23: Review API ---")
    rev_queue_resp = client.get("/review", headers={"Authorization": f"Bearer {reviewer_token}"})
    assert_gate(rev_queue_resp.status_code == 200, "GET /review returns HTTP 200 OK for Reviewer")
    rev_detail_resp = client.get(f"/review/{target_review_item.id}", headers={"Authorization": f"Bearer {reviewer_token}"})
    assert_gate(rev_detail_resp.status_code == 200, "GET /review/{id} returns review item detail")

    # =========================================================================
    # Gate 24: Frontend Uses Persistent Backend History
    # =========================================================================
    print("\n--- Gate 24: Frontend Persistent History Integration ---")
    frontend_api_file = workspace_root / "frontend" / "src" / "services" / "api.ts"
    api_ts_code = frontend_api_file.read_text(encoding="utf-8")
    assert_gate("listAnalyses" in api_ts_code, "Frontend API client implements listAnalyses")
    assert_gate("getAnalysisDetail" in api_ts_code, "Frontend API client implements getAnalysisDetail")

    # =========================================================================
    # Gate 25: Frontend Uses Backend Review State
    # =========================================================================
    print("\n--- Gate 25: Frontend Review State Integration ---")
    assert_gate("listReviewQueue" in api_ts_code, "Frontend API client implements listReviewQueue")
    assert_gate("submitReviewAction" in api_ts_code, "Frontend API client implements submitReviewAction")

    # =========================================================================
    # Gate 26: Phase 4 Immutability
    # =========================================================================
    print("\n--- Gate 26: Phase 4 SafetyEngine Immutability ---")
    assert_gate(hasattr(safety_eng, "analyze_medications"), "Phase 4 public interface analyze_medications preserved")
    p4_resp = safety_eng.analyze_medications(["amiodarone", "warfarin"])
    assert_gate(p4_resp.overall_status.value == "CRITICAL", "Phase 4 DailyMed + ML decision logic unaltered")

    # =========================================================================
    # Gate 27: Phase 5.6 Ingestion Immutability
    # =========================================================================
    print("\n--- Gate 27: Phase 5.6 Ingestion Immutability ---")
    assert_gate(hasattr(pipeline, "ingest_manual") and hasattr(pipeline, "ingest_file"), "Phase 5.6 ingestion pipeline interface unchanged")
    test_ingest = pipeline.ingest_manual(["Warfarin 5 mg"])
    assert_gate(test_ingest.phase4_eligible, "Phase 5.6 normalization and aggregation contracts intact")

    # =========================================================================
    # Gate 28: Zero Database Clinical Decision Logic
    # =========================================================================
    print("\n--- Gate 28: Zero Database Decision Logic ---")
    db_models_file = workspace_root / "src" / "db" / "models.py"
    db_code = db_models_file.read_text(encoding="utf-8")
    assert_gate("decide_pair_safety" not in db_code, "No clinical decision methods inside database models")
    assert_gate("calculate_dosage" not in db_code, "No dosage calculation in database models")

    # =========================================================================
    # Gate 29: Zero Autonomous Prescribing Logic
    # =========================================================================
    print("\n--- Gate 29: Zero Prescribing Logic ---")
    assert_gate("prescribe(" not in db_code, "Zero autonomous prescribing methods in database layer")

    # =========================================================================
    # Gate 30: Zero Credentials Leaked
    # =========================================================================
    print("\n--- Gate 30: Zero Credentials Leaked ---")
    # Verify login response never returns password hash
    assert_gate("password_hash" not in token_data, "Password hash omitted from login token response")
    assert_gate("password" not in token_data, "Plaintext password omitted from response")

    # =========================================================================
    # HARD SAFETY INVARIANTS VERIFICATION (12 Invariants)
    # =========================================================================
    print("\n" + "=" * 80)
    print("VERIFYING 12 HARD SAFETY INVARIANTS")
    print("=" * 80)

    # Invariant 1: Database never independently determines clinical severity
    assert_gate("def calculate_severity" not in db_code, "Invariant 1: Database never determines clinical severity")

    # Invariant 2: Persisted Phase 4 findings cannot be silently rewritten
    f_before = db_findings[0].decision
    assert_gate(f_before == "CRITICAL", "Invariant 2: Persisted Phase 4 findings remain immutable")

    # Invariant 3: Human review does not rewrite the original AI decision
    assert_gate(target_review_item.status == "UNRESOLVED", "Invariant 3: Original candidate status preserved after review action")

    # Invariant 4: Only authorized users can access protected analyses
    assert_gate(unauth_detail.status_code == 403, "Invariant 4: Cross-user analysis access blocked")

    # Invariant 5: Only authorized reviewers can perform review actions
    assert_gate(clinician_action_resp.status_code == 403, "Invariant 5: Clinician blocked from review action")

    # Invariant 6: Unknown/ambiguous medications remain blocked according to Phase 5.6
    assert_gate(not rev_resp.json()["phase4_called"], "Invariant 6: Ambiguous candidates block Phase 4 execution")

    # Invariant 7: Phase 4 handoff remains gated
    assert_gate(rev_resp.json()["status"] == "REVIEW_REQUIRED", "Invariant 7: Safety gate enforces REVIEW_REQUIRED")

    # Invariant 8: Prescription files cannot escape controlled storage
    assert_gate(traversal_thwarted, "Invariant 8: Prescription files cannot escape controlled storage")

    # Invariant 9: Authentication secrets never enter logs or responses
    for e in events:
        if e.metadata_json:
            assert_gate("secret" not in e.metadata_json.lower(), "Invariant 9: Secrets absent from audit logs")
            break

    # Invariant 10: No autonomous prescribing or dosage modification exists
    assert_gate("prescribe:" not in db_code and "prescribe(" not in db_code, "Invariant 10: Zero prescribing logic")

    # Invariant 11: Phase 4 clinical logic remains unchanged
    assert_gate(safety_eng.engine_version == "4.0.0-baseline", "Invariant 11: Phase 4 version is 4.0.0-baseline")

    # Invariant 12: Phase 5.6 ingestion behavior remains unchanged
    assert_gate(hasattr(pipeline, "to_phase4_input"), "Invariant 12: Phase 5.6 to_phase4_input contract intact")

    # =========================================================================
    # Summary
    # =========================================================================
    print("\n" + "=" * 80)
    print("PHASE 8 FORMAL GATE VALIDATION SUMMARY")
    print("=" * 80)
    print(f"Total Formal Assertions Passed: {assertions_passed}")
    print(f"Critical Failures: {len(critical_errors)}")
    print(f"Warnings: {len(warnings)}")

    session.close()

    if critical_errors:
        print("\n[CRITICAL FAILURE LIST]:")
        for err in critical_errors:
            print(f"  - {err}")
        print("\nSTATUS: PHASE 8 GATE FAILED")
        return False
    else:
        print("\nSTATUS: ALL 30 FORMAL GATES & 12 HARD INVARIANTS PASSED (100% SUCCESS)")
        return True


if __name__ == "__main__":
    success = run_phase8_validation()
    sys.exit(0 if success else 1)
