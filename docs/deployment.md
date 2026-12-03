# MediSafe AI — Production Deployment Guide

This guide covers deploying MediSafe AI across local development, containerized environments, and cloud staging.

---

## 1. System Requirements

- **Python**: 3.10 to 3.13 (Python 3.11 recommended for Docker).
- **Node.js**: 18.x or 20.x (with `npm`).
- **PostgreSQL**: 15+ (PostgreSQL 16 recommended).
- **Memory**: Minimum 2 GB RAM (4 GB recommended for OCR CPU models).
- **CPU**: Standard x86_64 architecture (strictly zero discrete GPU required).

---

## 2. Environment Variables Configuration

Copy `.env.example` to `.env` in the project root:

```bash
cp .env.example .env
```

### Required Configuration Keys:
```env
MEDISAFE_ENVIRONMENT=production
MEDISAFE_DATABASE_URL=postgresql+psycopg://user:password@host:5432/medisafe_db
MEDISAFE_AUTH_SECRET=generate_with_openssl_rand_hex_32
MEDISAFE_ALLOWED_ORIGINS=https://app.medisafe.org
MEDISAFE_LOG_LEVEL=INFO
MEDISAFE_STORAGE_ROOT=storage/prescriptions
```

> **SECURITY INVARIANT**: Never commit `.env` containing real database passwords or auth secrets to version control.

---

## 3. Database Migration

Run Alembic migrations to construct the normalized schema:

```bash
# Upgrade database to latest schema version
alembic upgrade head
```

Verify that all 8 core tables exist: `users`, `analyses`, `medications`, `findings`, `review_items`, `review_actions`, `analysis_files`, `audit_events`.

---

## 4. Local Deployment (Development / Evaluation)

### Terminal 1: Backend API
```powershell
# Install backend dependencies
pip install -r requirements.txt

# Start backend ASGI server
uvicorn src.api.app:app --host 0.0.0.0 --port 8000 --reload
```

### Terminal 2: Frontend Client
```powershell
cd frontend
npm install
npm run dev
```

Visit `http://localhost:5173` in your browser.

---

## 5. Containerized Deployment (Docker Compose)

The project includes `Dockerfile`, `docker-compose.yml` (local stack with PostgreSQL), and `docker-compose.prod.yml` (production container configuration).

### Run Local Container Stack:
```bash
docker-compose up --build -d
```

This starts:
1. `medisafe-postgres`: PostgreSQL 16 on port 5432 with healthchecks.
2. `medisafe-backend`: FastAPI application on port 8000 connected to PostgreSQL.

---

## 6. Frontend Production Build

The React frontend should be compiled to static assets and served via an edge CDN, Nginx, or Cloudflare Pages:

```bash
cd frontend
npm run build
```

The compiled production bundle is emitted to `frontend/dist/`.

Configure your frontend environment variable `VITE_API_BASE_URL` to point to the production backend API gateway:
```bash
export VITE_API_BASE_URL=https://api.medisafe.org
npm run build
```

---

## 7. Production Reverse Proxy (Nginx HTTPS Configuration)

```nginx
server {
    listen 443 ssl http2;
    server_name api.medisafe.org;

    ssl_certificate /etc/letsencrypt/live/api.medisafe.org/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/api.medisafe.org/privkey.pem;

    client_max_body_size 15M;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

---

## 8. Verification & Health Monitoring

Verify backend availability using the built-in probes:

```bash
# Liveness probe
curl -f https://api.medisafe.org/health

# Readiness probe (verifies PostgreSQL, models, storage)
curl -f https://api.medisafe.org/ready
```
