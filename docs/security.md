# MediSafe AI — Security Architecture & Data Protection Specification

This document details the security controls, cryptographic standards, and privacy architecture implemented in MediSafe AI.

---

## 1. Authentication & Credential Storage

1. **Password Hashing**:
   - Algorithm: **PBKDF2-HMAC-SHA256**.
   - Iterations: **310,000** rounds.
   - Salt: Unique, cryptographically secure 16-byte random salt generated via `secrets.token_bytes(16)`.
   - Storage Format: `pbkdf2_sha256$<iterations>$<salt_hex>$<hash_hex>`.
   - Plaintext passwords are never persisted to disk, never printed to standard output, and never entered into log files.

2. **Access Token Architecture**:
   - Short-lived signed JSON Web Tokens (JWT) using HMAC-SHA256 (`HS256`).
   - Signed using environment secret `MEDISAFE_AUTH_SECRET`.
   - Expiration enforced via `exp` claims (default: 480 minutes / 8 hours).
   - Password hashes are strictly excluded from token payloads and user profile responses.

---

## 2. Role-Based Access Control (RBAC)

The system enforces 3 discrete authorization tiers:

| Role | Authorizations | Restrictions |
| :--- | :--- | :--- |
| **`ADMIN`** | User provisioning, role assignment, system telemetry, audit trail inspection | Cannot alter immutable Phase 4 findings or audit records |
| **`CLINICIAN`** | Submit regimens for analysis (`POST /analyze`), view own analysis history (`GET /analyses`) | Cannot access other clinicians' analyses, cannot action review queue, cannot manage users |
| **`REVIEWER`** | Access global review queue (`GET /review`), record human review actions (`POST /review/{id}/action`) | Cannot manage users, cannot rewrite original AI findings |

---

## 3. Insecure Direct Object Reference (IDOR) Defense

- **Analysis Ownership Check**:
  When a user requests `GET /analyses/{analysis_id}`, the backend verifies:
  ```python
  if current_user.role == UserRole.CLINICIAN and analysis.user_id != current_user.id:
      raise HTTPException(status_code=403, detail="Access denied.")
  ```
- **Review Item Scoping**: Clinicians may only view review items originating from analyses they submitted. Cross-clinician requests return HTTP 403 Forbidden.

---

## 4. Path Traversal & Controlled File Storage

1. **Storage Isolation**: Uploaded prescription binaries are written to `storage/prescriptions/` using randomly generated UUID4 identifiers (`<uuid4>.<ext>`). User-supplied filenames are never used as filesystem target paths.
2. **Containment Verification**:
   The `FileStorageService` enforces a strict directory boundary check:
   ```python
   clean_name = os.path.basename(original_filename.replace("\\", "/"))
   target_path = (self.base_dir / secure_filename).resolve()
   if not str(target_path).startswith(str(self.base_dir)):
       raise PermissionError("Path traversal attempt detected. Storage rejected.")
   ```
3. **Integrity Hashing**: A SHA-256 cryptographic digest is calculated over the byte content upon arrival and stored in `analysis_files`.

---

## 5. File Upload & Magic Byte Verification

- Uploads are restricted to an explicit extension whitelist (`.pdf`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`, `.tiff`, `.tif`).
- File size is hard-bounded at 15 MB (`MAX_FILE_SIZE_BYTES`).
- Header magic bytes are validated before processing (e.g. `%PDF-` for PDFs, `\x89PNG` for PNG images). Mismatches are rejected with HTTP 400 Bad Request.

---

## 6. SQL Injection Prevention

- 100% of database interactions are orchestrated through SQLAlchemy 2.0 ORM using strictly parameterized SQL statements.
- Adversarial inputs (`' OR '1'='1`, `'; DROP TABLE users; --`) are treated as literal string values and cannot escape parameter bindings.

---

## 7. Data Privacy & Minimization

- **Synthetic Clinical Data Policy**: All test fixtures, seeding scripts, and demo documents utilize strictly synthetic data. Real patient names, medical record numbers (MRNs), and addresses are strictly prohibited.
- **Audit Redaction**: Passwords, tokens, database URLs, and unparsed prescription images are completely excluded from audit logs and operational loggers.
