# MediSafe AI — Render Backend & Database Deployment Guide

**Document:** `docs/RENDER_DEPLOYMENT.md`  
**Target:** Render Web Service (FastAPI Docker) + Render PostgreSQL + Persistent Disk  
**Status:** Deployment Guide (Repository Prepared — Deployment Not Yet Executed)  
**Safety Status:** Phase 4 Clinical Engine (`v4.0.0-baseline`) & Phase 5.6 Ingestion (`v5.6.0`) 100% Preserved  

---

## 1. Architecture Overview

```
                      ┌──────────────────────────┐
                      │          VERCEL          │
                      │ React 18 / Vite Frontend │
                      └─────────────┬────────────┘
                                    │ HTTPS (API requests)
                                    ▼
                      ┌──────────────────────────┐
                      │      RENDER SERVICE      │
                      │  FastAPI (Docker 3.11)   │
                      │  EasyOCR (CPU) + PyTorch │
                      │  Phase 4 SafetyEngine    │
                      │  Phase 5.6 Ingestion     │
                      └─────────────┬────────────┘
                                    │
                       ┌────────────┴────────────┐
                       ▼                         ▼
            ┌─────────────────────┐   ┌─────────────────────┐
            │  Render PostgreSQL  │   │   Persistent Disk   │
            │   Application DB    │   │ /app/storage/presc. │
            └─────────────────────┘   └─────────────────────┘
```

---

## 2. Step-by-Step Render Deployment Workflow

Follow these 16 steps sequentially to deploy MediSafe AI backend to Render.

### Step 1 — Push Repository to GitHub
Ensure the local Git repository is committed and pushed to your remote GitHub repository:
```bash
git add .
git commit -m "feat(deploy): prepare MediSafe AI for Render and Vercel cloud deployment"
git push origin main
```

### Step 2 — Create Render PostgreSQL Database
1. Log in to your [Render Dashboard](https://dashboard.render.com).
2. Click **New +** in the top navigation and select **PostgreSQL**.
3. Configure the database instance:
   - **Name:** `medisafe-db`
   - **Database Name:** `medisafe`
   - **User:** `medisafe_user`
   - **Region:** Choose the region closest to your users (e.g., `Oregon (US West)` or `Frankfurt (EU Central)`).
   - **PostgreSQL Version:** 16 (or latest stable).
   - **Plan:** `Starter` (or higher for persistent production workloads).
4. Click **Create Database**.
5. Once provisioned, locate the **Internal Database URL** (for services running in the same Render region) and **External Database URL**.

### Step 3 — Create Render Web Service
1. In the Render Dashboard, click **New +** and select **Web Service**.
2. Alternatively, if using the Render Blueprint, click **Blueprints** and connect `render.yaml`.
3. To configure manually, proceed to Step 4.

### Step 4 — Select Repository
1. Connect your GitHub account if not already linked.
2. Select the repository: `MediSafe-AI` (or your repository name).
3. Select the branch: `main`.

### Step 5 — Configure Docker Deployment
1. Under **Language / Runtime**, select **Docker**.
2. **Dockerfile Path:** `./Dockerfile`
3. **Docker Context Directory:** `.` (repository root).
4. **Instance Type / Plan:** `Starter` (2 GB RAM recommended for PyTorch CPU + EasyOCR inference).
5. **Region:** Ensure it matches the region of `medisafe-db` created in Step 2.

### Step 6 — Configure Production Environment Variables
Under the **Environment Variables** section of the Web Service, add the following key-value pairs:

| Environment Variable | Value / Configuration | Description |
| :--- | :--- | :--- |
| `MEDISAFE_ENVIRONMENT` | `production` | Enables strict production guards (blocks SQLite fallback). |
| `MEDISAFE_DATABASE_URL` | *Use Render "Add from Database" → `medisafe-db` → `Internal Connection String`* | Internal PostgreSQL connection URL. Normalized automatically to `postgresql+psycopg://`. |
| `MEDISAFE_AUTH_SECRET` | *Click "Generate" or provide 64-char random hex string* | Secret key for signing JWT tokens and password hashing. |
| `MEDISAFE_STORAGE_ROOT` | `/app/storage/prescriptions` | Mount destination of the persistent disk. |
| `MEDISAFE_ALLOWED_ORIGINS` | `https://<YOUR-VERCEL-DOMAIN>.vercel.app` | Comma-separated list of allowed origins. No wildcard `*`. |
| `MEDISAFE_TOKEN_EXPIRE_MINUTES` | `480` | JWT token lifetime (8 hours). |
| `MEDISAFE_LOG_LEVEL` | `INFO` | Application log level. |

> [!WARNING]
> Never set `MEDISAFE_ALLOWED_ORIGINS` to `*` in production. Wildcard origins combined with `allow_credentials=True` are blocked by browsers and rejected by MediSafe AI safety guards.

### Step 7 — Configure Persistent Disk
Render Web Services have an ephemeral filesystem by default. Uploaded prescription files must be persisted to a disk.
1. Scroll down to the **Disks** section in your Web Service settings.
2. Click **Add Disk**.
3. Configure the disk:
   - **Name:** `medisafe-prescriptions`
   - **Mount Path:** `/app/storage/prescriptions`
   - **Size:** `10 GB` (Starter disk).
4. Click **Save Changes**.

### Step 8 — Configure Health Check
1. Under **Advanced Settings**, locate **Health Check Path**.
2. Set the path to:
   ```text
   /health
   ```
3. Render will poll this endpoint during rolling deploys to ensure the container is alive before traffic routing.

### Step 9 — Run Database Migrations
Before the API serves traffic, the PostgreSQL schema must be created and stamped via Alembic.

**Option A — Render Shell (Recommended):**
1. Once the service finishes building, navigate to the **Shell** tab in the Render Dashboard for `medisafe-backend`.
2. Execute the Alembic migration command:
   ```bash
   alembic upgrade head
   ```
3. Expected output:
   ```text
   INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
   INFO  [alembic.runtime.migration] Will assume transactional DDL.
   INFO  [alembic.runtime.migration] Running upgrade  -> 001_initial, Initial Phase 8 Schema
   ```

**Option B — Pre-Deploy Command:**
In Render service settings, configure the **Pre-Deploy Command**:
```bash
alembic upgrade head
```
Render will automatically execute migrations before each release.

### Step 10 — Obtain Backend URL
1. Copy the provisioned HTTPS URL from the top of the Render service page:
   ```text
   https://medisafe-backend-xxxx.onrender.com
   ```
2. Note this URL for configuring Vercel in Step 15.

### Step 11 — Test /health (Liveness Probe)
From your terminal or browser, verify basic HTTP liveness:
```bash
curl -i https://medisafe-backend-xxxx.onrender.com/health
```
**Expected Response:**
```http
HTTP/2 200 OK
content-type: application/json

{"status":"ok","service":"medisafe-ai","phase4":"available","phase5":"available"}
```

### Step 12 — Test /ready (Readiness Probe)
Verify that PostgreSQL, SafetyEngine singletons, and Persistent Storage are fully operational:
```bash
curl -i https://medisafe-backend-xxxx.onrender.com/ready
```
**Expected Response:**
```http
HTTP/2 200 OK
content-type: application/json

{
  "status": "ready",
  "service": "medisafe-ai",
  "checks": {
    "database": "ok",
    "safety_engine": "ok",
    "storage": "ok"
  },
  "database": "connected",
  "phase4": "available",
  "phase5": "available",
  "storage": "available"
}
```
*If the database or storage is not connected, the endpoint returns `HTTP 503 Service Unavailable` with `status: "degraded"`.*

### Step 13 — Configure CORS for Vercel
1. Note your Vercel deployment URL (e.g., `https://medisafe-ai.vercel.app`).
2. In Render Dashboard → `medisafe-backend` → **Environment**, update:
   ```text
   MEDISAFE_ALLOWED_ORIGINS=https://medisafe-ai.vercel.app
   ```
3. Save changes. Render will automatically redeploy the service with updated CORS headers.

### Step 14 — Deploy Frontend to Vercel
Follow the comprehensive instructions in [`docs/VERCEL_DEPLOYMENT.md`](file:///v:/MediSafe%20AI/docs/VERCEL_DEPLOYMENT.md) to deploy the React 18 / Vite frontend.

### Step 15 — Configure VITE_API_BASE_URL on Vercel
In the Vercel Dashboard project settings:
```text
VITE_API_BASE_URL=https://medisafe-backend-xxxx.onrender.com
```
Trigger a redeployment of the frontend so Vite bakes the URL into the production bundle.

### Step 16 — Test Complete End-to-End Flow
Open the Vercel URL in your browser:
1. Register a test clinician account (`clinician@hospital.org`).
2. Log in and verify JWT authentication header is established.
3. Test a manual analysis: `Warfarin` + `Amiodarone`. Verify `CRITICAL` interaction finding appears.
4. Test an unknown medication: `Inverpram 50mg`. Verify ambiguity gating blocks Phase 4 handoff.
5. Upload a prescription document (`.pdf` or `.png`). Verify EasyOCR extraction and storage persistence.
6. Verify audit trail and review queue entries are recorded.

---

## 3. Render Blueprint Deployment (render.yaml)

As an alternative to manual web console creation, this repository provides `render.yaml` declaring:
- Web service with Docker runtime
- Starter PostgreSQL database (`medisafe-db`)
- 10 GB persistent disk (`medisafe-prescriptions`) mounted at `/app/storage/prescriptions`
- Auto-generated `MEDISAFE_AUTH_SECRET`
- Direct database connection wiring

**To deploy using the Blueprint:**
1. In Render Dashboard, click **Blueprints** → **New Blueprint Instance**.
2. Select your `MediSafe-AI` repository.
3. Render reads `render.yaml` and provisions both the database and web service in a single coordinated transaction.
4. Provide `MEDISAFE_ALLOWED_ORIGINS` when prompted.
5. Once provisioned, execute Step 9 (`alembic upgrade head`).

---

## 4. Troubleshooting & Common Pitfalls

### Issue 1: Database Connection Error (`psycopg.OperationalError`)
- **Cause:** Render internal database hostname resolved incorrectly or database not yet ready.
- **Fix:** Ensure `MEDISAFE_DATABASE_URL` uses the **Internal Database URL** if both services are in the same Render region. MediSafe AI automatically transforms `postgres://` into `postgresql+psycopg://`.

### Issue 2: Port Binding Mismatch / Healthcheck Timeout
- **Cause:** Container listening on static port 8000 while Render expects `$PORT` (typically 10000).
- **Fix:** Verified resolved in Dockerfile:
  `CMD ["sh", "-c", "exec uvicorn src.api.app:app --host 0.0.0.0 --port ${PORT:-8000} --workers 2 --no-access-log"]`
  Render injects `$PORT` dynamically, and the entrypoint binds directly to it.

### Issue 3: EasyOCR Cold-Start Latency
- **Cause:** EasyOCR downloads detection and recognition models (~100 MB) into `~/.EasyOCR/model` on initial cold start.
- **Mitigation:** The Dockerfile container start period is configured to 30s. Allow 60–90 seconds for initial container boot on first deployment.

### Issue 4: CORS Errors in Browser Console
- **Symptom:** `Access to fetch at 'https://...' from origin 'https://...' has been blocked by CORS policy`.
- **Fix:** Verify `MEDISAFE_ALLOWED_ORIGINS` on Render exactly matches the Vercel URL protocol and domain without trailing slash (e.g., `https://medisafe-ai.vercel.app`, NOT `https://medisafe-ai.vercel.app/`).

### Issue 5: Uploaded Files Missing After Container Redeployment
- **Cause:** Persistent disk was not mounted or `MEDISAFE_STORAGE_ROOT` did not match disk mount path.
- **Fix:** Verify Disk Mount Path is `/app/storage/prescriptions` and `MEDISAFE_STORAGE_ROOT=/app/storage/prescriptions`.
