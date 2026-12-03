# MediSafe AI — Phase 8 Architecture Audit & System Boundary Specification
**Document:** `reports/phase_8_architecture_audit.md`  
**Date:** 2026-10-04  
**Status:** Pre-Implementation Specification & Design Contract  
**Pipeline Base:** Phase 4 (SafetyEngine v4.0.0-baseline) & Phase 5.6 (DocumentIngestionPipeline v5.6.0) Immutable

---

## 1. Existing Architecture Overview

The system currently operates across three decoupled layers:

```
[ Frontend: React 18 + Vite 5 + Tailwind CSS ]
                 │ (HTTP JSON / Multipart)
                 ▼
[ Phase 6 API: FastAPI Application Factory ]
                 │
      ┌──────────┴──────────┐
      ▼                     ▼
[ Phase 5.6 Ingestion ]  [ Phase 4 SafetyEngine ]
(PyMuPDF + EasyOCR +     (DailyMed Corpus +
 Aggregator + Ontology)   Gradient-Boosted ML +
                          Uncertainty Engine)
                 │
                 ▼
[ Ephemeral Audit: JSONL File Append ]
```

1. **Frontend Presentation & Input Layer (`frontend/`)**:
   - Single-page application using React, Vite, Tailwind CSS, Lucide icons.
   - Centralized API client (`src/services/api.ts`) communicates with FastAPI backend.
   - Currently stores session analysis results in ephemeral React state (`sessionHistory`).
   - Contains zero clinical decision logic, zero ML models, zero drug normalization, and zero dosage altering capabilities.

2. **Backend API Layer (`src/api/`)**:
   - FastAPI application (`src/api/app.py`) providing `/health`, `/analyze` (manual list and file upload), and `/audit/{audit_id}` endpoints.
   - Manages request validation, file upload validation (15 MB, magic byte verification), and temporary file handling.
   - Holds pre-warmed singletons for `DocumentIngestionPipeline` and `SafetyEngine`.
   - Contains zero clinical decision logic or independent severity classification.

3. **Phase 5.6 Ingestion Pipeline (`src/ocr/`)**:
   - Deterministic extraction: Digital PDF extraction (PyMuPDF) and image OCR (EasyOCR CPU).
   - Regex-based medication candidate extraction.
   - Drug name normalization against master ontology (3,346 pharmaceutical entities).
   - Multi-occurrence prescription aggregator (`PrescriptionMedicationList`): computes conflicts, duplicate canonical entries, and gates Phase 4 handoff (`phase4_eligible`).

4. **Phase 4 Clinical Safety Engine (`src/safety/`)**:
   - Authoritative DailyMed structured product label interaction census.
   - 23-feature gradient-boosted ML classifier (`HistGradientBoostingClassifier`).
   - Uncertainty classification and duplicate therapy detection.
   - Pure clinical function: given canonical drugs, produces deterministic pairwise decisions (`CRITICAL`, `ADVISORY`, `REVIEW`, `NO_DOCUMENTED_INTERACTION`).

---

## 2. Current Audit Mechanism

- **Current Implementation**: When Phase 4 executes, `SafetyEngine` constructs an `AuditRecord` object. In `src/api/routes/analyze.py` and `src/api/routes/audit.py`, records are appended as newline-delimited JSON (`.jsonl`) to `data/metadata/safety_audit_log.jsonl`.
- **Retrieval**: `GET /audit/{audit_id}` reads the `.jsonl` file line-by-line to match `audit_id`.
- **Limitations of Current Audit**:
  - Unauthenticated access: Anyone with an `audit_id` can fetch the record.
  - No user association: Does not track *who* submitted the analysis or *who* reviewed it.
  - Incomplete event coverage: Does not log authentication attempts, file uploads, review actions, or blocked analyses.
  - File-based concurrency: Plain JSONL file appends are vulnerable to file-locking conflicts under concurrent production write workloads.

---

## 3. Current Analysis Lifecycle

```
Client Request (Manual List or File Upload)
  │
  ▼
API Validation (Payload schema, file size ≤ 15MB, magic byte check)
  │
  ▼
Ingestion Pipeline (Phase 5.6)
  ├─ Multi-page PDF text / Image OCR
  ├─ Candidate extraction & normalization
  └─ Prescription aggregation
  │
  ▼
Safety Gate Check: (processing_complete == True AND phase4_eligible == True)
  │
  ├─ NO ──► Block Phase 4 handoff
  │          Return AnalyzeResponse:
  │          status = "REVIEW_REQUIRED"
  │          phase4_called = False
  │          review_items = [...]
  │
  └─ YES ─► Execute Phase 4 SafetyEngine
             Return AnalyzeResponse:
             status = "READY_FOR_SAFETY_ANALYSIS"
             phase4_called = True
             overall_status = "CRITICAL" | "ADVISORY" | "REVIEW" | "NO_DOCUMENTED_INTERACTION"
             pair_findings = [...]
             audit_record = AuditRecordResponse(...)
```

---

## 4. Required Persistent Entities

To support production persistence without modifying clinical logic, the following relational entities are required:

| Entity | Purpose | Key Attributes |
| :--- | :--- | :--- |
| `users` | Role-based clinical identities | `id`, `email`, `password_hash`, `role` (`ADMIN`, `CLINICIAN`, `REVIEWER`), `is_active`, timestamps |
| `analyses` | Immutable record of an analysis run | `id`, `user_id`, `input_type`, `status`, `overall_status`, `phase4_called`, `phase4_eligible`, `idempotency_key`, `reason`, timestamps |
| `analysis_files` | Metadata for ingested files (files stored in object/file storage) | `id`, `analysis_id`, `original_filename`, `content_type`, `size_bytes`, `sha256_hash`, `storage_path`, timestamps |
| `medications` | Extracted and normalized drug entities | `id`, `analysis_id`, `raw_text`, `canonical_name`, `strength`, `frequency`, `resolution_status`, `resolution_confidence`, `source_type`, `source_page` |
| `findings` | Phase 4 pairwise interaction findings | `id`, `analysis_id`, `pair_id`, `drug_a_raw`, `drug_b_raw`, `drug_a_canonical`, `drug_b_canonical`, `decision`, `confidence`, `evidence_status`, `model_probability`, `explanation_summary` |
| `review_items` | Items mandating clinical review | `id`, `analysis_id`, `candidate_id`, `raw_text`, `status`, `reason`, `candidates_json`, `source_page`, `review_status` (`PENDING_REVIEW`, `IN_REVIEW`, `REVIEWED`) |
| `review_actions` | Human-in-the-loop decisions | `id`, `review_item_id`, `reviewer_id`, `action` (`CONFIRMED`, `DISMISSED`, `NEEDS_MORE_INFORMATION`), `notes`, `created_at` |
| `audit_events` | Append-only clinical compliance log | `id`, `event_type`, `user_id`, `analysis_id`, `ip_address`, `timestamp`, `details_json` |

---

## 5. Authentication Boundary

- **Credential Storage**: Passwords hashed using Argon2id or bcrypt with salt. Plaintext passwords never stored, never logged, never returned.
- **Token Mechanism**: Standard JWT (JSON Web Tokens) or cryptographically secure short-lived bearer tokens signed with `MEDISAFE_AUTH_SECRET`.
- **Protection**:
  - `POST /auth/login` accepts email + password; returns token + user profile (role, email, id).
  - `POST /auth/register` (admin only or initial setup).
  - Protected endpoints require `Authorization: Bearer <token>`.
  - Passwords and tokens explicitly scrubbed from server loggers and exception handlers.

---

## 6. Authorization Boundary (RBAC)

Three discrete roles:

1. **`ADMIN`**:
   - User administration (create/deactivate users, change roles).
   - System-wide audit inspection (`GET /audit/events`).
   - System telemetry and database health inspection.

2. **`CLINICIAN`**:
   - Submit medication lists or prescription documents for analysis (`POST /analyze`).
   - View their own submitted analyses (`GET /analyses`, `GET /analyses/{id}`).
   - View review queue for cases they submitted.

3. **`REVIEWER`**:
   - Access global pending review queue (`GET /review`).
   - Inspect cases blocked by unresolved, ambiguous, or conflicting items (`GET /review/{id}`).
   - Record formal review actions (`POST /review/{id}/action`).

**Boundary Rule**: Clinicians cannot access another clinician's analyses unless specifically authorized. Direct object reference vulnerabilities (IDOR) are prevented by querying `WHERE analysis.user_id == current_user.id` for non-admin/non-reviewer queries.

---

## 7. Database Boundary & Data Flow

- **Database Engine**: PostgreSQL for production/staging environments.
- **ORM**: SQLAlchemy 2.0 (typed declarative mapping).
- **Migrations**: Alembic for version-controlled, reproducible schema migrations.
- **Testing**: SQLite in-memory or dedicated test PostgreSQL (`MEDISAFE_TEST_DATABASE_URL`).
- **Isolation Guarantee**: The database layer is strictly a persistence and retrieval layer. It executes zero clinical calculations, zero drug similarity matching, and zero severity ranking.

---

## 8. File-Storage Boundary (`FileStorageService`)

- **Rule**: Raw image and PDF files are NEVER stored as BLOBs inside PostgreSQL.
- **Storage Strategy**:
  - Prescriptions saved to dedicated secure filesystem storage directory (`storage/prescriptions/`).
  - Filename is generated as a cryptographically random UUID (`<uuid4>.<ext>`), never using user-supplied names.
  - Filesystem path traversal attempts (`../`, absolute paths) are rejected at the service boundary.
  - Database stores only the metadata (`storage_reference`, `sha256_hash`, `size_bytes`, `original_filename`).
  - Architecture allows drop-in replacement with S3/GCS object storage without modifying API or business logic.

---

## 9. Human-Review Boundary & Non-Destructive Decision Model

A critical clinical safety invariant governs human review:
> **A human reviewer action must NEVER overwrite, delete, or mutate the original Phase 4 AI finding.**

- **Data Flow**:
  1. Phase 5.6 / Phase 4 produces the original analysis output. This output is persisted in `analyses`, `medications`, `findings`, and `review_items`.
  2. If `review_items` are present or status is `REVIEW_REQUIRED`, review items start in `PENDING_REVIEW`.
  3. A licensed reviewer investigates and records a `review_action` (`CONFIRMED`, `DISMISSED`, `NEEDS_MORE_INFORMATION`).
  4. The original finding remains 100% intact and unchanged.
  5. The UI and API present both layers: `original_ai_decision` + `human_review_status`.
  6. An append-only audit event (`REVIEW_ACTIONED`) is written.

---

## 10. Phase 4 SafetyEngine Immutability Requirements

- **Engine Version**: Must remain `4.0.0-baseline`.
- **Public Interface**: Must preserve `analyze_medications(medications, patient_context) -> SafetyAnalysisResponse`.
- **Logic**: No modifications to DailyMed evidence lookup, 23-feature model weights, operating thresholds (0.20 / 0.50), confidence categorization, or duplicate detection.
- **Contract**: Phase 4 only accepts clean canonical drug names (`to_phase4_input()`). Phase 8 persistence wrapper must not alter inputs to or outputs from Phase 4.

---

## 11. Phase 5.6 Ingestion Pipeline Immutability Requirements

- **Interface**: Must preserve `DocumentIngestionPipeline.ingest_manual()` and `DocumentIngestionPipeline.ingest_file()`.
- **Aggregation Contracts**: `PrescriptionMedicationList`, `PrescriptionStatus`, `MedicationCandidate`, `ResolutionStatus`.
- **Gate Contract**: `processing_complete == True` and `phase4_eligible == True` gating remains the sole gatekeeper for Phase 4 execution.
- **Normalization Engine**: Master drug catalog (3,346 entities) and fuzzy matching thresholds remain unmodified.

---

## 12. Conclusion & Verification Plan

With the architectural boundaries firmly established, Phase 8 implementation can proceed systematically without risk of duplicate models or clinical logic contamination:

1. **Database & ORM Setup** (`src/db/database.py`, `src/db/models.py`, `src/db/session.py`).
2. **Alembic Migrations** (`src/db/migrations/`).
3. **Authentication & RBAC** (`src/api/auth.py`, `src/api/routes/auth.py`).
4. **File Storage Service** (`src/storage/file_storage.py`).
5. **Transactional Persistence Service** (`src/services/persistence_service.py`).
6. **API Route Updates & Review Endpoints** (`src/api/routes/analyze.py`, `src/api/routes/review.py`, `src/api/routes/history.py`).
7. **Append-Only Audit Event Service** (`src/services/audit_service.py`).
8. **Frontend Integration** (Auth UI, persistent History, interactive Review Queue).
9. **Formal Gate Validation** (`src/phase8/validate_phase8.py` with 30 formal gates & 12 invariants).
