# MediSafe AI — Phase 10.2 Cloud Deployment Checklist

**Document:** `reports/phase_10_2_cloud_deployment_checklist.md`  
**Phase:** Phase 10.2 — Render + Vercel Cloud Deployment Preparation  
**Target:** Render (Backend + PostgreSQL + Persistent Disk) + Vercel (Frontend)  
**Status:** Repository Prepared — Awaiting Cloud Infrastructure Provisioning  

---

## 1. Pre-Deployment Repository Audit

- [x] **GitHub repository current:** All local code changes, Dockerfile updates, and configuration manifests committed.
- [x] **Dockerfile reviewed:** Base `python:3.11-slim`, PyTorch CPU wheel from official PyTorch index, EasyOCR/PyMuPDF system libraries, dynamic `$PORT` binding (`${PORT:-8000}`), non-root `medisafe` user (`UID 10001`).
- [x] **Production PostgreSQL required:** `is_production_mode()` in `src/db/database.py` blocks missing URLs and SQLite in production; auto-normalizes `postgres://` to `postgresql+psycopg://`.
- [x] **Storage environment configured:** `FileStorageService` respects `MEDISAFE_STORAGE_ROOT` for persistent disk mounting; path traversal defense and SHA-256 integrity verified.
- [x] **CORS configured:** `get_cors_origins()` strictly rejects wildcard `*` with credentials and parses comma-separated origins from `MEDISAFE_ALLOWED_ORIGINS`.
- [x] **Health endpoint available:** `GET /health` operational, sub-millisecond response, does not depend on database or external services.
- [x] **Readiness endpoint available:** `GET /ready` operational, verifies PostgreSQL connectivity (`SELECT 1`), SafetyEngine singleton status, and persistent storage writability; returns HTTP 503 if any dependency fails.
- [x] **Alembic migration available:** `src/db/migrations` with `001_initial_phase8_schema.py` ready for `alembic upgrade head`; auto-creation disabled in production.
- [x] **Frontend API URL configurable:** `frontend/src/services/api.ts` consumes `import.meta.env.VITE_API_BASE_URL` with clean trailing-slash removal.
- [x] **No secrets in frontend:** Frontend codebase verified zero leakage of `MEDISAFE_AUTH_SECRET`, database passwords, or private keys.
- [x] **No localhost production dependency:** Zero hardcoded localhost references in production code paths (`http://localhost:8000` is purely a local fallback when `VITE_API_BASE_URL` is unset).
- [x] **No wildcard production CORS:** `src/api/dependencies.py` sanitizes out `*` from allowed origins.

---

## 2. Render Deployment Verification

- [ ] **PostgreSQL created:** `medisafe-db` (PostgreSQL 16) provisioned on Render.
- [ ] **Backend service created:** `medisafe-backend` (Docker runtime) created and linked to Git repository.
- [ ] **Environment variables configured:**
  - `MEDISAFE_ENVIRONMENT=production`
  - `MEDISAFE_DATABASE_URL` (bound from `medisafe-db` internal connection string)
  - `MEDISAFE_AUTH_SECRET` (Render-generated 256-bit secret)
  - `MEDISAFE_STORAGE_ROOT=/app/storage/prescriptions`
  - `MEDISAFE_ALLOWED_ORIGINS=https://<VERCEL-APP>.vercel.app`
- [ ] **Persistent disk configured:** 10 GB disk `medisafe-prescriptions` mounted at `/app/storage/prescriptions`.
- [ ] **Migration executed:** `alembic upgrade head` executed via Render Shell or Pre-Deploy command.
- [ ] **/health returns 200:** `curl https://<RENDER-BACKEND>.onrender.com/health` returns `{"status":"ok"}`.
- [ ] **/ready returns 200:** `curl https://<RENDER-BACKEND>.onrender.com/ready` returns `{"status":"ready","database":"connected"}`.

---

## 3. Vercel Deployment Verification

- [ ] **Frontend deployed:** Vercel project created with Root Directory set to `frontend`.
- [ ] **VITE_API_BASE_URL configured:** Points to `https://<RENDER-BACKEND>.onrender.com`.
- [ ] **Production build succeeds:** `npm run build` (`tsc && vite build`) executes cleanly on Vercel edge workers.
- [ ] **Browser loads dashboard:** Dashboard loads over HTTPS with zero client-side JavaScript crashes.
- [ ] **Backend API reachable:** Network requests from Vercel browser client reach Render backend over HTTPS.
- [ ] **Authentication works:** Clinician registration and login establish valid JWT session.
- [ ] **Analysis works:** Analysis requests complete and render clinical finding cards.

---

## 4. End-to-End Clinical Safety Verification

- [ ] **Manual medication analysis:** Submitting multi-drug regimen returns authoritative interaction and duplicate therapy cards.
- [ ] **Warfarin + Amiodarone:** Submitting Warfarin + Amiodarone produces `CRITICAL` severity finding, DailyMed evidence citations, and human review flag.
- [ ] **Unknown medication:** Submitting unrecognized drug string (`Inverpram 50mg`) triggers unknown/ambiguous gating; strictly blocked from Phase 4 handoff.
- [ ] **Prescription upload:** Uploading `.pdf` or image prescription extracts text via PyMuPDF/EasyOCR, parses candidate medications, and persists binary to persistent disk.
- [ ] **Review workflow:** Flagged interactions appear in `/review`; clinician confirmation or dismissal persists without modifying original AI finding.
- [ ] **History:** Previous analyses load persistently from PostgreSQL on `/history` page.
- [ ] **Logout/login:** Logging out clears JWT from `sessionStorage`; logging back in restores session and clinician badge.
- [ ] **Audit behavior:** All analysis requests, review actions, and logins write immutable records to the PostgreSQL `audit_events` table.
