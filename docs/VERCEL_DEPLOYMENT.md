# MediSafe AI — Vercel Frontend Deployment Guide

**Document:** `docs/VERCEL_DEPLOYMENT.md`  
**Target:** Vercel (React 18 / Vite 5 / TailwindCSS SPA)  
**Status:** Deployment Guide (Repository Prepared — Deployment Not Yet Executed)  
**Safety Invariant:** Frontend is strictly a presentation client. All clinical decision logic remains exclusively on the Render backend.

---

## 1. Overview & Architecture

The MediSafe AI frontend is built with React 18, Vite 5, TypeScript, and TailwindCSS. It connects to the Render backend via secure HTTPS REST API calls with JWT bearer authentication.

```
┌────────────────────────────────────────────────────────┐
│                   VERCEL EDGE NETWORK                  │
│                                                        │
│  React 18 SPA (Vite 5)                                 │
│  - Presentation Layer & User Interface                 │
│  - SPA Routing Rewrites (frontend/vercel.json)         │
│  - Static Asset Delivery                               │
└───────────────────────────┬────────────────────────────┘
                            │ HTTPS (API requests)
                            │ Bearer <JWT>
                            ▼
┌────────────────────────────────────────────────────────┐
│                   RENDER WEB SERVICE                   │
│                                                        │
│  FastAPI Backend (EasyOCR + PyTorch CPU + SafetyEngine)│
│  - Phase 4 Authoritative Safety Engine                 │
│  - Phase 5.6 Document Ingestion Pipeline               │
│  - Clinical Decision Verification                      │
└────────────────────────────────────────────────────────┘
```

---

## 2. Vercel Deployment Configuration Summary

| Setting | Configuration Value | Notes |
| :--- | :--- | :--- |
| **Framework Preset** | `Vite` | Detected automatically by Vercel |
| **Root Directory** | `frontend` | **CRITICAL:** MediSafe AI is a monorepo; root directory MUST be set to `frontend` |
| **Build Command** | `npm run build` | Runs `tsc && vite build` |
| **Output Directory** | `dist` | Default output folder for Vite builds |
| **Install Command** | `npm install` | Installs dependencies defined in `frontend/package.json` |
| **Node.js Version** | `18.x` or `20.x` | Supported LTS versions |

---

## 3. Step-by-Step Vercel Deployment Instructions

### Step 1 — Import Git Repository
1. Log in to your [Vercel Dashboard](https://vercel.com).
2. Click **Add New...** → **Project**.
3. Under **Import Git Repository**, find and select your `MediSafe-AI` repository.
4. Click **Import**.

### Step 2 — Configure Project Settings
In the **Configure Project** screen:
1. **Project Name:** `medisafe-ai` (or your preferred project name).
2. **Framework Preset:** Select **Vite** (if not auto-detected).
3. **Root Directory:**
   - Click **Edit** next to Root Directory.
   - Select the `frontend` folder.
   - Click **Continue**.
4. **Build and Output Settings:**
   - **Build Command:** Keep default (`npm run build` or toggle override to `npm run build`).
   - **Output Directory:** Keep default (`dist`).
   - **Install Command:** Keep default (`npm install`).

### Step 3 — Configure Production Environment Variables
Under **Environment Variables**, configure the public API endpoint:

| Key | Value | Scope |
| :--- | :--- | :--- |
| `VITE_API_BASE_URL` | `https://<YOUR-RENDER-BACKEND>.onrender.com` | Production, Preview, Development |

> [!CAUTION]
> **Zero Backend Secrets Rule:**
> NEVER define `MEDISAFE_AUTH_SECRET`, `MEDISAFE_DATABASE_URL`, or database credentials in Vercel environment variables.
> All `VITE_*` variables are embedded into client-side JavaScript bundles and are publicly readable by anyone inspecting the web page.

### Step 4 — Deploy
1. Click **Deploy**.
2. Vercel will clone the `frontend` directory, install dependencies, execute `tsc && vite build`, and deploy static assets to the global edge network.
3. Upon completion, copy your provisioned Vercel domain (e.g., `https://medisafe-ai.vercel.app`).

### Step 5 — Configure Backend CORS
1. Copy your Vercel deployment URL (e.g., `https://medisafe-ai.vercel.app`).
2. Go to your **Render Dashboard** → `medisafe-backend` → **Environment**.
3. Set:
   ```text
   MEDISAFE_ALLOWED_ORIGINS=https://medisafe-ai.vercel.app
   ```
4. Save and let the Render service redeploy.

---

## 4. SPA Routing Configuration (`vercel.json`)

Vite single-page applications handle client-side routing in the browser. When a user navigates directly or refreshes deep links such as `/analyze`, `/review`, or `/history`, Vercel must route requests back to `/index.html`.

This repository includes [`frontend/vercel.json`](file:///v:/MediSafe%20AI/frontend/vercel.json):
```json
{
  "rewrites": [
    {
      "source": "/(.*)",
      "destination": "/index.html"
    }
  ],
  "headers": [
    {
      "source": "/(.*)",
      "headers": [
        {
          "key": "X-Content-Type-Options",
          "value": "nosniff"
        },
        {
          "key": "X-Frame-Options",
          "value": "DENY"
        },
        {
          "key": "X-XSS-Protection",
          "value": "1; mode=block"
        },
        {
          "key": "Referrer-Policy",
          "value": "strict-origin-when-cross-origin"
        }
      ]
    }
  ]
}
```

---

## 5. End-to-End Verification Checklist

After deploying both frontend (Vercel) and backend (Render):

1. **Dashboard Loading:**
   - Navigate to `https://<YOUR-VERCEL-DOMAIN>.vercel.app`.
   - Verify page renders without console JavaScript errors.
   - Verify clinical disclaimer banner is prominently displayed.

2. **Backend Connectivity:**
   - Check browser developer tools Network tab.
   - Verify initial `/health` probe returns `200 OK`.

3. **Clinician Authentication:**
   - Register a clinician user via `/register`.
   - Log in and verify JWT token is stored securely in `sessionStorage`.
   - Verify user role badge displays `CLINICIAN`.

4. **Manual Analysis:**
   - Enter `Lisinopril` and `Potassium Chloride`.
   - Click **Run Safety Analysis**.
   - Verify hyperkalemia interaction finding is returned with DailyMed citation and evidence tier.

5. **Human Review Queue:**
   - Navigate to `/review`.
   - Confirm flagged critical interactions appear in the queue for confirmation or dismissal.

6. **History:**
   - Navigate to `/history`.
   - Confirm analysis history is persistent and loaded from the Render PostgreSQL database.
