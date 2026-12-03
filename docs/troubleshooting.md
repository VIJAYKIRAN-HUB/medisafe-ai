# MediSafe AI — Operations & Troubleshooting Manual

This manual provides actionable diagnostic procedures and resolution steps for common operational issues.

---

## 1. Backend Service Diagnostics

### Issue: Backend fails to start with `ModuleNotFoundError` or syntax error
- **Cause**: Missing runtime dependency or improper Python path.
- **Resolution**:
  ```bash
  # Ensure virtual environment is active and dependencies are installed
  pip install -r requirements.txt
  
  # Run uvicorn from the workspace root directory:
  uvicorn src.api.app:app --host 0.0.0.0 --port 8000 --reload
  ```

### Issue: Backend takes 30+ seconds to initialize on startup
- **Cause**: PyTorch and EasyOCR CPU models are loading into system RAM during pre-warming.
- **Diagnostic**: Check application logs for:
  `Initializing MediSafe AI backend singletons (Phase 4 SafetyEngine & Phase 5 Ingestion Pipeline)...`
- **Resolution**: This is normal during initial cold startup. Subsequent route calls execute in sub-millisecond time.

---

## 2. Database & Migration Diagnostics

### Issue: Database connection error (`psycopg.OperationalError: connection refused`)
- **Cause**: PostgreSQL service is stopped or connection string in `MEDISAFE_DATABASE_URL` is incorrect.
- **Resolution**:
  1. Verify PostgreSQL service status:
     ```bash
     pg_isready -h localhost -p 5432
     ```
  2. If using Docker container:
     ```bash
     docker-compose up -d postgres
     ```
  3. Verify `.env` configuration:
     ```env
     MEDISAFE_DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/medisafe_db
     ```
  4. For local testing without PostgreSQL, unset `MEDISAFE_DATABASE_URL` to automatically fall back to the development database (`data/medisafe_dev.db`).

### Issue: Alembic migration fails (`Target database is not up to date`)
- **Resolution**:
  ```bash
  # Inspect migration status
  alembic current
  
  # Apply all pending migrations
  alembic upgrade head
  ```

---

## 3. Frontend Diagnostics

### Issue: Frontend displays "Backend Offline" indicator in top navbar
- **Cause**: FastAPI server is not running on port 8000 or CORS origin is blocked.
- **Resolution**:
  1. Test backend liveness directly from terminal:
     ```bash
     curl -f http://localhost:8000/health
     ```
  2. Verify CORS whitelist in `.env`:
     ```env
     MEDISAFE_ALLOWED_ORIGINS=http://localhost:5173,http://localhost:3000
     ```

### Issue: Frontend build fails during `npm run build`
- **Resolution**:
  ```bash
  cd frontend
  # Clean build artifacts and reinstall packages
  rm -rf dist node_modules
  npm install
  npm run build
  ```

---

## 4. Authentication Diagnostics

### Issue: Login returns `HTTP 401 Unauthorized ("Invalid email or password")`
- **Cause**: User account does not exist or credentials mismatch.
- **Resolution**:
  1. Re-seed synthetic demo accounts:
     ```bash
     python scripts/seed_demo.py
     ```
  2. Login using standard synthetic demo credentials:
     - Clinician: `demo.clinician@hospital.org` / `DemoPassword2026!`
     - Reviewer: `demo.reviewer@hospital.org` / `DemoPassword2026!`
     - Admin: `demo.admin@hospital.org` / `DemoPassword2026!`

---

## 5. Prescription File Upload Diagnostics

### Issue: Upload fails with `HTTP 415 ("Unsupported file extension")`
- **Cause**: File extension is not in the whitelist (`.pdf`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`, `.tiff`, `.tif`).
- **Resolution**: Convert document to standard PDF or PNG before upload.

### Issue: Upload fails with `HTTP 400 ("File content corrupted or does not match declared extension")`
- **Cause**: File header magic bytes do not match declared extension (e.g. text file renamed to `.pdf`).
- **Resolution**: Ensure file is a genuine PDF or image with intact binary headers.
