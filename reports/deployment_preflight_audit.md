# MediSafe AI — Deployment Pre-Flight Audit Report

**Document:** `reports/deployment_preflight_audit.md`  
**Task Identifier:** `preflight_phase10`  
**Date:** October 2026  
**Auditor:** Antigravity AI Release Engineering  
**Scope:** Pre-deployment verification of code, containers, database, auth, storage, and documentation.  

---

## 1. Executive Summary

This pre-flight audit inspects the active codebase of MediSafe AI prior to cloud deployment.  
The audit verified that the core application architecture, clinical decision invariants, and database persistence layers are solid. However, several critical configuration and documentation discrepancies were uncovered that must be addressed before initiating an actual cloud deployment.

### Pre-Flight Verdict:
# **NOT READY FOR CLOUD DEPLOYMENT (UNTIL 4 PRE-FLIGHT FIXES ARE APPLIED)**

---

## A. VERIFIED (CONFIRMED IN ACTUAL SOURCE CODE)

### 1. Actual OCR & Document Ingestion Implementation
- **OCR Engine:** Strictly **EasyOCR** (`import easyocr` in `src/ocr/engine.py` line 43; `self.reader = easyocr.Reader(lang_list=self.languages, gpu=False)`).
- **GPU Enforcement:** Forced CPU execution (`self.gpu = False`) ensuring deterministic operation without CUDA hardware.
- **Digital PDF Extraction:** Handled via **PyMuPDF** (`import pymupdf as fitz` in `src/ocr/ingestion.py` line 25; text extracted via `page.get_text("text")`).
- **Scanned PDF Rendering:** Handled via PyMuPDF pixmap rendering (`page.get_pixmap(dpi=200)` saved to temporary `.png`), subsequently ingested by EasyOCR.
- **String Matching:** Uses Python standard library `difflib.SequenceMatcher` in `src/ocr/normalizer.py`.
- **Phase 4 Handoff Gate:** `plist.phase4_eligible` gate in `src/ocr/aggregator.py` and `src/api/routes/analyze.py` strictly blocks unresolvable, ambiguous, or incomplete extractions from reaching Phase 4.

### 2. Authentication & Authorization Implementation
- **Password Hashing:** PBKDF2-HMAC-SHA256 (`hashlib.pbkdf2_hmac("sha256", ...)` in `src/api/auth.py`).
- **Exact PBKDF2 Iteration Count:** **310,000 iterations** (`HASH_ITERATIONS = 310_000` in `src/api/auth.py` line 33), exceeding the OWASP minimum recommendation.
- **Salt Generation:** Cryptographically secure 16-byte random salt (`secrets.token_bytes(16)`).
- **JWT Implementation:** Pure Python HMAC-SHA256 signature verification (`HS256`).
- **JWT Secret Source:** Read from `MEDISAFE_AUTH_SECRET` environment variable with fallback.
- **Token Expiration:** Configurable via `MEDISAFE_TOKEN_EXPIRE_MINUTES` (defaults to 480 minutes / 8 hours).
- **Credential Exposure:** `UserResponse` Pydantic schema strictly excludes `password_hash`. Zero credential leakage in API responses or audit logs.

### 3. Database Configuration
- **Database URL Variable:** Configured via `MEDISAFE_DATABASE_URL` (with `MEDISAFE_TEST_DATABASE_URL` for isolated test runs).
- **PostgreSQL Connection Pool:** Configured in `src/db/database.py` (`pool_size=10`, `max_overflow=20`, `pool_recycle=3600`, `pool_pre_ping=True`).
- **Migrations:** Managed via Alembic (`alembic upgrade head`) referencing `src/db/migrations/`.
- **Relational Tables (8 total):** `users`, `analyses`, `medications`, `findings`, `review_items`, `review_actions`, `analysis_files`, `audit_events`.

### 4. File Storage Security
- **Filename Sanitization:** Files are stored under random UUID names (`<uuid4>.<ext>`) in `src/storage/file_storage.py`.
- **Path Traversal Defense:** `os.path.basename` strips directory traversal sequences; strict `startswith(base_dir)` containment checks prevent directory breakout.
- **File Integrity:** SHA-256 digest computed during storage and recorded in relational metadata.
- **Upload Boundaries:** 15 MB file size limit enforced at the API route layer (`src/api/routes/analyze.py`).

### 5. Frontend API Configuration
- **API Base URL:** Sourced from `import.meta.env.VITE_API_BASE_URL` in `frontend/src/services/api.ts` line 24.
- **Localhost Isolation:** `http://localhost:8000` is used only as a default fallback; no application view hardcodes localhost endpoints.
- **Secret Hygiene:** Frontend bundle and environment files contain zero backend credentials or JWT signing secrets.

### 6. CORS Configuration
- **Origin Control:** Controlled via `MEDISAFE_ALLOWED_ORIGINS` environment variable.
- **No Wildcard:** Wildcard `*` is prohibited when credentials are transmitted; explicit origin lists are passed to FastAPI `CORSMiddleware`.

### 7. Clinical Logic Immutability
- **Phase 4 SafetyEngine:** Locked to `4.0.0-baseline` with 17,042 DailyMed rules.
- **Phase 5.6 Ingestion Pipeline:** Locked to `5.6.0`.
- **Zero Autonomous Prescribing:** Neither database models nor API routes provide prescribing, diagnosing, or autonomous dosage adjustment functions.

---

## B. INCONSISTENT DOCUMENTATION (CODE VS DOCS AUDIT)

The audit identified the following distinct discrepancies between the actual implementation and existing documentation/reports:

| Item | Actual Code Implementation | Documented Claim | Affected Documentation Files |
| :--- | :--- | :--- | :--- |
| **OCR Engine** | **EasyOCR** (`import easyocr` in `src/ocr/engine.py`) | **Tesseract OCR** | `Dockerfile` line 14 (`apt install tesseract-ocr`), `README.md` lines 76 & 180, `docs/deployment.md` line 18 |
| **PBKDF2 Iterations** | **310,000 iterations** (`HASH_ITERATIONS = 310_000` in `src/api/auth.py`) | **100,000 iterations** | `reports/phase_10_release_validation.md`, `reports/phase_10_security_report.md`, `README.md` line 194 |
| **ML Model Type** | **HistGradientBoostingClassifier** (scikit-learn) in `src/safety/ml_predictor.py` | **LightGBM Classifier** | `README.md` lines 70 & 163, `docs/architecture.md` |
| **Dockerfile Base** | `python:3.11-slim as base` in `Dockerfile` line 4 | `python:3.13-slim` | `reports/phase_10_deployment_report.md` line 21 |
| **Storage Root Env** | `FileStorageService` defaults to `storage/prescriptions`; does NOT read `MEDISAFE_STORAGE_ROOT` in constructor | Documents `MEDISAFE_STORAGE_ROOT=` | `.env.example`, `reports/phase_10_architecture_audit.md` |
| **String Matcher** | Uses Python's built-in `difflib.SequenceMatcher` | "Jaro-Winkler + Levenshtein / rapidfuzz" | `README.md` line 77 |

---

## C. DEPLOYMENT BLOCKERS (MUST BE FIXED BEFORE CLOUD DEPLOYMENT)

1. **Dockerfile Dependencies Mismatch (EasyOCR vs Tesseract):**
   - **Issue:** `Dockerfile` installs `tesseract-ocr` via `apt-get`, but does NOT install PyTorch/Torchvision required by `easyocr`. When building a clean Docker container from `requirements.txt`, `easyocr` will attempt to install PyTorch CPU wheels which can fail or exceed image size limits if not properly configured.
   - **Impact:** The backend container will fail during image build or crash on startup during singleton pre-warming (`_ = get_ingestion_pipeline()`).
   - **Fix:** Update `Dockerfile` to install PyTorch CPU wheels cleanly and remove unnecessary `tesseract-ocr` system packages.

2. **Silent SQLite Fallback in Production:**
   - **Issue:** In `src/db/database.py`, if `MEDISAFE_DATABASE_URL` is omitted or misconfigured in cloud environment variables, the engine silently falls back to `sqlite:///data/medisafe_dev.db`.
   - **Impact:** In a stateless cloud container (e.g. AWS ECS, GCP Cloud Run), the app will write to an ephemeral SQLite database and lose all user accounts, review queues, and audit events upon container restart without raising an error.
   - **Fix:** In production mode (`MEDISAFE_ENVIRONMENT=production`), the application should raise a strict `RuntimeError` if `MEDISAFE_DATABASE_URL` is missing or starts with `sqlite`.

3. **Ephemeral Local Storage on Serverless Containers:**
   - **Issue:** `src/storage/file_storage.py` writes uploaded prescriptions to local disk (`storage/prescriptions/`).
   - **Impact:** On serverless cloud container platforms without persistent NFS/EBS volumes, uploaded prescription files are destroyed when instances scale down or restart.
   - **Fix:** Cloud deployment must configure a persistent volume mount (e.g., AWS EFS, GCP Persistent Disk, or Kubernetes PVC) mapped to `/app/storage/prescriptions`, or introduce an S3/GCS blob adapter.

4. **Storage Root Environment Variable Disconnect:**
   - **Issue:** `FileStorageService` in `src/storage/file_storage.py` does not check `os.getenv("MEDISAFE_STORAGE_ROOT")`.
   - **Impact:** Setting `MEDISAFE_STORAGE_ROOT=/mnt/persistent_storage` in cloud environment variables has no effect because `FileStorageService` ignores it unless passed via code.
   - **Fix:** Update `FileStorageService.__init__` to check `os.getenv("MEDISAFE_STORAGE_ROOT")` before defaulting to local workspace root.

---

## D. NON-BLOCKING ISSUES (ACCEPTABLE FOR INITIAL DEPLOYMENT)

1. **EasyOCR CPU Model Download on Cold Start:**
   - On first execution, `easyocr.Reader(download_enabled=True)` downloads model weights (`craft_mlt_25k.pth` and `english_g2.pth`, ~100MB) from GitHub to `~/.EasyOCR/model`.
   - In containerized production, this can cause a 15–30 second cold-start delay during the first request or container startup.
   - *Recommendation:* Pre-download model weights into the Docker image during the build stage.
2. **Synchronous EasyOCR Latency:**
   - CPU-bound OCR on scanned images takes 1.5–2.5 seconds per page.
   - While fully functional for demo/MVP scale, high-throughput cloud deployments should offload OCR to background Celery/Redis workers.
3. **Hardcoded Dev Secret Fallback:**
   - `AUTH_SECRET` in `src/api/auth.py` has a fallback development secret. In production, `MEDISAFE_AUTH_SECRET` must be set via cloud secrets manager.

---

## E. REQUIRED FIXES BEFORE CLOUD DEPLOYMENT

Before executing `docker build` or deploying to AWS/GCP:

1. **Fix `src/storage/file_storage.py`**:
   Add `os.getenv("MEDISAFE_STORAGE_ROOT")` lookup in `FileStorageService.__init__`.
2. **Fix `src/db/database.py`**:
   Enforce that `MEDISAFE_DATABASE_URL` is required and non-SQLite when `MEDISAFE_ENVIRONMENT=production`.
3. **Fix `Dockerfile`**:
   Remove `tesseract-ocr` and configure PyTorch CPU installation (`pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu` followed by `pip install -r requirements.txt`).
4. **Synchronize Documentation**:
   Update `README.md` and documentation files to correctly specify **EasyOCR** (not Tesseract), **310,000 PBKDF2 iterations** (not 100,000), and **HistGradientBoostingClassifier** (not LightGBM).

---
*MediSafe AI Release Engineering Directorate — Deployment Pre-Flight Audit*
