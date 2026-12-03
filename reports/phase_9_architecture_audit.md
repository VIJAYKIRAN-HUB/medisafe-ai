# MediSafe AI — Phase 9 Architecture & Reliability Audit
**Document:** `reports/phase_9_architecture_audit.md`  
**Date:** 2026-10-04  
**Status:** Pre-Test Comprehensive Audit & Scope Specification  
**System Version:** Phase 8 Complete (PostgreSQL Persistence, RBAC, Review Queue, Audit Trail)  
**Safety Invariant:** Phase 4 Clinical Engine & Phase 5.6 Ingestion Pipeline are 100% Immutable  

---

## 1. Executive Summary & Purpose

Phase 9 evaluates MediSafe AI under realistic operational, stress, and security conditions without expanding clinical functionality. The purpose is to demonstrate whether the current end-to-end architecture behaves reliably, safely, and predictably across the entire lifecycle:
```
Client Request (Manual or Document) 
   ──► Auth Verification (JWT / PBKDF2)
   ──► Pre-Processing & Validation (15 MB, Magic Bytes, Traversal Check)
   ──► Document Ingestion (PyMuPDF + EasyOCR)
   ──► Normalization (3,346 Entity Ontology)
   ──► Aggregation & Phase 4 Gate (phase4_eligible == True)
   ──► Phase 4 Safety Analysis (DailyMed + 23-Feature Gradient Boosted Classifier)
   ──► Transactional Database Persistence (PostgreSQL / SQLite Test)
   ──► Dual-Write Compliance Audit Trail (DB + JSONL)
   ──► Human-in-the-Loop Review Queue (Non-destructive Actions)
```

This audit establishes the baseline architectural boundaries, data flows, and technical debt prior to executing the Phase 9 test suite.

---

## 2. Request & Communication Lifecycle

### 2.1 Manual Regimen Request Flow
1. Client issues `POST /analyze` with JSON payload `{ "input_type": "manual", "medications": ["Warfarin 5 mg", "Amiodarone 200 mg"] }`.
2. Request passes optional or mandatory `Authorization: Bearer <token>`.
3. Dependency injection provides pre-warmed singletons `DocumentIngestionPipeline` and `SafetyEngine`.
4. `DocumentIngestionPipeline.ingest_manual()` extracts medication candidates and standardizes string representations.
5. `CandidateNormalizer` queries the master drug ontology (3,346 pharmaceutical entities).
6. `PrescriptionAggregator` merges occurrences, checks for conflicts, and computes `phase4_eligible` and `processing_complete`.
7. **Clinical Safety Gate**:
   - If `phase4_eligible == True`: Calls `SafetyEngine.analyze_medications()`. Returns status `READY_FOR_SAFETY_ANALYSIS` and clinical pairwise findings.
   - If `phase4_eligible == False`: Skips Phase 4. Returns status `REVIEW_REQUIRED`, `phase4_called=False`, and detailed `review_items`.
8. Persistence wrapper executes: records `analyses`, `medications`, `findings`, and `review_items` in a single transactional unit.
9. Append-only `audit_events` row and JSONL entry are recorded.
10. JSON response returned to caller with latency metrics in `processing_metadata`.

### 2.2 Prescription Document Upload Flow
1. Client issues multipart/form-data upload to `POST /analyze` or `POST /analyze/file`.
2. File extension is validated against whitelist (`.pdf`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`, `.tiff`, `.tif`).
3. Payload is bounded at 15 MB (`MAX_FILE_SIZE_BYTES`).
4. File signature (magic bytes) is checked against known header bytes (`%PDF-`, `\x89PNG`, `\xff\xd8\xff`, `RIFF...WEBP`, etc.).
5. File is stored via `FileStorageService` in `storage/prescriptions/` under a secure UUID name with SHA-256 digest calculated.
6. A temporary working copy is processed via `DocumentIngestionPipeline.ingest_file()`.
7. PyMuPDF inspects digital text layer; routes pages with < 10 characters to EasyOCR CPU engine.
8. Extracted candidates proceed through normalization, aggregation, and the Phase 4 handoff gate.
9. Persistence layer records analysis, file metadata (`analysis_files`), and audit events.
10. Temporary files and underlying `SpooledTemporaryFile` instances are closed and deleted in `finally` blocks.

---

## 3. Authentication & Authorization Boundaries

### 3.1 Authentication Flow
- **Registration**: `POST /auth/register` creates a user record with PBKDF2-HMAC-SHA256 hashed password (310,000 iterations, 16-byte random salt).
- **Login**: `POST /auth/login` verifies password using constant-time `hmac.compare_digest`. Issues short-lived signed JWT bearer token (HMAC-SHA256 signed with `MEDISAFE_AUTH_SECRET`).
- **Token Verification**: `get_current_user` decodes token header and payload, verifies signature, validates expiration (`exp`), and ensures the user exists and is active.
- **Redaction Invariant**: Plaintext passwords and password hashes are strictly scrubbed from API schemas, responses, and loggers.

### 3.2 Role-Based Access Control (RBAC) Boundaries
The system defines 3 discrete authorization tiers:

| Role | Permitted Operations | Explicit Prohibitions |
| :--- | :--- | :--- |
| **`ADMIN`** | User provisioning, role assignment, system-wide history inspection, audit inspection | Cannot alter immutable Phase 4 findings or audit events |
| **`CLINICIAN`** | Submit analyses (`POST /analyze`), inspect own analyses (`GET /analyses`), inspect own review items | Forbidden from user management (`/auth/users`), forbidden from cross-user analyses, forbidden from review actioning |
| **`REVIEWER`** | Inspect global review queue (`GET /review`), inspect review details, submit review actions (`POST /review/{id}/action`) | Forbidden from user management, forbidden from rewriting AI decisions |

### 3.3 Insecure Direct Object Reference (IDOR) Boundaries
- In `GET /analyses/{analysis_id}`, non-admin Clinicians are checked against `analysis.user_id == current_user.id`. Unauthorized access triggers HTTP 403 Forbidden.
- In `GET /review/{review_id}`, Clinicians can only inspect items belonging to analyses they submitted; cross-user inspections return HTTP 403.
- In `POST /review/{review_id}/action`, only `REVIEWER` or `ADMIN` roles are accepted; Clinicians receive HTTP 403 Forbidden.

---

## 4. File-Storage & Path Security Boundary

- **Path Traversal Protection**: `FileStorageService` strips directory traversal markers (`../`, `..\`) and uses `os.path.basename`. Files are written exclusively into `storage/prescriptions/<uuid4>.<ext>`.
- **Containment Check**: Strict prefix check `str(target_path).startswith(str(self.base_dir))` rejects attempts to escape controlled storage.
- **Database Decoupling**: Prescription binaries are stored in the filesystem, never as binary large objects (BLOBs) inside PostgreSQL.
- **Retention & Cleanup**: Temporary processing files are unlinked in `finally` blocks; `SpooledTemporaryFile` and multipart forms are closed.

---

## 5. Clinical Decision Engine & Ingestion Immutability

### 5.1 Phase 4 SafetyEngine Immutability
- Version: `4.0.0-baseline`.
- Evidence Source: DailyMed census (17,042 interaction pairs).
- Classifier: HistGradientBoosting 23-feature model with 0.20 and 0.50 threshold boundaries.
- Operating Constraint: Zero database logic may modify, augment, or recalculate clinical severity (`CRITICAL`, `ADVISORY`, `REVIEW`, `NO_DOCUMENTED_INTERACTION`).

### 5.2 Phase 5.6 Ingestion Pipeline Immutability
- Pipeline Version: `5.6.0`.
- Aggregator Contract: `PrescriptionMedicationList` maintains candidate provenance, conflict flags, and the `phase4_eligible` gate.
- Gate Invariant: No ambiguous, unresolved, or conflicting medication candidate is permitted to reach Phase 4.

---

## 6. Database Transaction & Review Governance

### 6.1 Transaction Boundaries
- An analysis and its child entities (`Medication`, `Finding`, `ReviewItem`, `AnalysisFile`) are committed together within a single transaction scope.
- In the event of persistence failure, SQLAlchemy nested transactions roll back completely, preventing orphaned records.
- In the event of total database unavailability, the API falls back safely to returning the structured clinical response with an audit warning.

### 6.2 Human-in-the-Loop Review Governance
- Human review decisions (`CONFIRMED`, `DISMISSED`, `NEEDS_MORE_INFORMATION`) are stored additively in the `review_actions` table.
- A human action **never** modifies or overwrites the original AI finding or candidate resolution status.
- The UI and API present both layers: `original_ai_decision` + `human_review_decision`.

---

## 7. Known Technical Debt & Existing Untested Areas

Prior to Phase 9, the following areas required investigation and formal test coverage:
1. **Resource Warning**: `ResourceWarning: unclosed SpooledTemporaryFile` noted during high-throughput file uploads (addressed by adding `await file.close()` and `await form.close()` in `src/api/routes/analyze.py`).
2. **Stress & Concurrency**: Behavior under concurrent duplicate requests with the same `Idempotency-Key` or simultaneous review actions needed automated thread-safety verification.
3. **Database Fault Simulation**: Behavior during forced mid-transaction database disconnections needed isolated simulation.
4. **Adversarial / Corrupted File Ingestion**: Formal verification across zero-byte files, corrupted PDF headers, rotated images, and blurry scans.
5. **Phase 4 & Phase 5.6 Regression**: Automated regression testing across known test vectors (Warfarin + Amiodarone, Fenofibric acid + Urokinase, conflicting dosages) to prove zero regression.

---

## 8. Audit Conclusion

The MediSafe AI architecture conforms strictly to the separation of concerns:
- **Presentation**: React Frontend (display only).
- **Orchestration**: FastAPI (routing, validation, auth).
- **Persistence & Audit**: PostgreSQL + SQLAlchemy (state and audit only).
- **Ingestion**: Phase 5.6 (deterministic extraction & normalization).
- **Clinical Intelligence**: Phase 4 SafetyEngine (authoritative, immutable decision engine).

Proceeding to Phase 9 test matrix construction and automated validation.
