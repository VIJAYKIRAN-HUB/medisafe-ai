# MediSafe AI — Phase 10 Architecture, Deployment & Production Readiness Audit

**Document:** `reports/phase_10_architecture_audit.md`  
**Date:** 2026-10-04  
**Status:** Complete System Baseline Audit  
**Target:** Phase 10 Production Deployment, Monitoring, Final Demo & Release Readiness  
**Safety Invariants Preserved:** Phase 4 Clinical Engine & Phase 5.6 Ingestion Pipeline are 100% Immutable  

---

## 1. Complete Architecture Overview

MediSafe AI is structured as a decoupled, multi-tenant, auditable clinical decision-support copilot:

```
                            [ Web Browser ]
                                   │
                                 HTTPS
                                   ▼
                 [ Frontend Web App: React 18 / Vite 5 ]
                 (Tailwind CSS, StatusBadges, Review Queue)
                                   │
                                 HTTPS (Bearer JWT / Multipart)
                                   ▼
                 [ Backend API Service: FastAPI 0.115+ ]
                 (Uvicorn ASGI, Lifespan Pre-warming, RBAC)
                                   │
             ┌─────────────────────┼─────────────────────┐
             ▼                     ▼                     ▼
     [ Auth & RBAC ]      [ Document Ingestion ]  [ File Storage ]
     (PBKDF2-HMAC-SHA256   (PyMuPDF + EasyOCR      (storage/prescriptions/
      JWT Bearer Tokens)    Candidate Normalizer    SHA-256 Digest UUIDs)
                                   │
                                   ▼ (Strict Gate: phase4_eligible == True)
                          [ Clinical Safety Engine ]
                          (v4.0.0-baseline DailyMed +
                           23-Feature HistGB Classifier)
                                   │
                                   ▼
                 [ Persistence Layer: PostgreSQL 16+ ]
                 (SQLAlchemy 2.0 Declarative ORM + Alembic)
                   ├── users               (RBAC Accounts)
                   ├── analyses            (Lifecycle records)
                   ├── medications         (Canonical entities)
                   ├── findings            (Phase 4 decisions)
                   ├── review_items        (Review candidates)
                   ├── review_actions      (Additive decisions)
                   ├── analysis_files      (File metadata)
                   └── audit_events        (Append-only compliance log)
```

---

## 2. Subsystem Architecture Audits

### 2.1 Backend Architecture (`src/api/`)
- **Factory & Lifespan**: `create_app()` initializes CORS, error handlers, and lifespan management. Lifespan pre-warms singletons (`SafetyEngine` and `DocumentIngestionPipeline`) and validates database connectivity.
- **Routing**: Cleanly modularized into `health`, `auth`, `analyze`, `review`, `history`, and `audit`.
- **Error Handling**: Custom exception handlers ensure zero internal stack trace leakage and uniform JSON error structures with unique request UUIDs.

### 2.2 Frontend Architecture (`frontend/`)
- **Framework**: React 18 + Vite 5 + Tailwind CSS.
- **State Management**: Centralized API service (`frontend/src/services/api.ts`) managing token storage, request timeouts, and error mapping.
- **Views**:
  - `Dashboard`: System status, overview metrics, quick navigation.
  - `Analyze`: Manual regimen entry and drag-and-drop prescription document upload.
  - `Results`: Pairwise findings, clinical explanations, duplicate therapies, disclaimers.
  - `ReviewPage`: Human-in-the-loop review queue for unresolved or ambiguous candidates with additive action controls.
  - `HistoryPage`: Real-time persistent PostgreSQL history with execution metrics and audit inspection.
  - `AboutPage`: Educational safety boundaries, disclaimer, and architectural disclosures.

### 2.3 Database Architecture (`src/db/`)
- **Engine**: PostgreSQL with SQLAlchemy 2.0 connection pooling (`pool_size=10`, `max_overflow=20`, `pool_pre_ping=True`).
- **Migrations**: Alembic version-controlled migration suite.
- **Isolation Guarantee**: Database contains zero clinical decision logic; acts exclusively as a state, audit, and provenance store.

### 2.4 Authentication & RBAC (`src/api/auth.py`)
- **Hashing**: PBKDF2-HMAC-SHA256 with 310,000 iterations and unique 16-byte random salts.
- **Tokens**: Short-lived JWT bearer tokens signed with `MEDISAFE_AUTH_SECRET`.
- **Roles**: Three distinct roles: `ADMIN`, `CLINICIAN`, `REVIEWER`.
- **IDOR Defense**: All protected resource lookups enforce user ownership or role entitlement.

### 2.5 File Storage Architecture (`src/storage/file_storage.py`)
- **Storage Strategy**: Files written to `storage/prescriptions/` using randomly generated UUID filenames (`<uuid4>.<ext>`).
- **Integrity**: SHA-256 digests computed and stored with file metadata.
- **Path Traversal Protection**: Directory traversal sequences (`../`, `..\`) are stripped; path containment is strictly verified.

### 2.6 Document Ingestion & OCR (`src/ocr/`)
- **PyMuPDF**: Digital text layer parsed directly (< 10 ms).
- **EasyOCR CPU**: Scanned images rendered and processed on CPU without GPU requirement.
- **Candidate Normalization**: Exact and fuzzy resolution against 3,346 master pharmaceutical entities.
- **Safety Handoff Gate**: Enforces `phase4_eligible == True`; blocks unresolvable, ambiguous, or empty prescriptions from reaching Phase 4.

### 2.7 Phase 4 Clinical Safety Engine (`src/safety/`)
- **Baseline Version**: `4.0.0-baseline` (Immutable).
- **Authoritative Census**: 17,042 DailyMed FDA-validated interaction pairs.
- **ML Classifier**: HistGradientBoosting 23-feature model.
- **Thresholds**: Critical (>= 0.50), Advisory (0.20 - 0.49), Review / Uncertainty.

---

## 3. Human Review & Audit Workflow

1. **Review Queue**: Triggered automatically when candidates have resolution status `UNRESOLVED`, `AMBIGUOUS`, `CONFLICT`, or `INVALID`.
2. **Review Actions**: Reviewers record `CONFIRMED`, `DISMISSED`, or `NEEDS_MORE_INFORMATION` with clinical justification notes.
3. **Non-Destructive Invariant**: The reviewer action is appended to `review_actions`. The original AI output remains permanently unmodified.
4. **Audit Trail**: Dual-write compliance trail (`audit_events` table + `safety_audit_log.jsonl`). Records are append-only and scrubbed of secrets.

---

## 4. Current Deployment Assumptions & Technical Debt

1. **Deployment Assumptions**:
   - Single backend container or ASGI worker instance running on Uvicorn.
   - Static frontend hosted via Vite production build served over CDN/Nginx.
   - Managed PostgreSQL instance accessible via `MEDISAFE_DATABASE_URL`.
   - Controlled local persistent volume for `storage/prescriptions/`.
2. **Technical Debt Resolved in Phase 9/10**:
   - Fixed `SyntaxError` in `analysis_repo.py` parameter type annotation.
   - Fixed `ResourceWarning: unclosed SpooledTemporaryFile` by ensuring explicit closure of upload files and multipart form instances.
   - Added `GET /ready` dependency probe endpoint.
3. **Remaining Known Limitations**:
   - EasyOCR CPU execution takes 1.5–2.5s per scanned raster page (digital PDFs are sub-10ms).
   - High-throughput production deployments would benefit from asynchronous Celery/Redis workers.

---

## 5. Required Production Changes

1. Provide production `Dockerfile` and `docker-compose.prod.yml`.
2. Ensure strict non-wildcard CORS configuration via `MEDISAFE_ALLOWED_ORIGINS`.
3. Provide `.env.example` with clear documentation of required variables.
4. Add deterministic synthetic demo seed mechanism (`scripts/seed_demo.py`).
5. Author complete documentation suite under `docs/`.
