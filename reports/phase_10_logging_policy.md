# MediSafe AI — Phase 10 Application Logging & Redaction Policy

**Document:** `reports/phase_10_logging_policy.md`  
**Date:** 2026-10-04  
**Status:** APPROVED & ACTIVE  
**Scope:** FastAPI Application, Uvicorn ASGI Server, PostgreSQL Audit Events, and File Storage  

---

## 1. Purpose & Principle

In medical software and healthcare decision-support environments, log hygiene is paramount to patient privacy and security compliance. This policy establishes the boundaries of what is captured in operational logs versus what is strictly forbidden and redacted.

**Core Mandate**:
> Operational logs must provide actionable debugging, latency telemetry, and audit compliance data **without exposing sensitive credentials, tokens, or protected health information (PHI)**.

---

## 2. Explicit Redaction Rules (What is NEVER Logged)

The following data elements are strictly prohibited from appearing in application log files, standard output, error dumps, or unhandled exception traces:

| Data Category | Specific Prohibited Attributes | Enforcement Mechanism |
| :--- | :--- | :--- |
| **Authentication Credentials** | Plaintext passwords, password hashes, salt strings | Scrubbed before schema parsing; omitted in repositories |
| **Cryptographic Secrets** | `MEDISAFE_AUTH_SECRET`, JWT signing keys, TLS private keys | Externalized to environment variables; never printed |
| **Session Tokens** | Full JWT bearer tokens, refresh tokens | Logged only as boolean presence (`authenticated=True`) |
| **Database Connection Strings**| `MEDISAFE_DATABASE_URL`, user/password parameters | URL masked in startup logs (e.g. `postgresql+psycopg://***@localhost:5432/medisafe`) |
| **Prescription Content & PHI** | Raw clinical images, handwritten text, patient names, MRNs | Files stored in controlled directory; unlinked from logs |
| **Full Request Payloads** | Complete multipart binary dumps or multiline payloads | Request size and content-type logged only |
| **Internal Stack Traces** | Python exception tracebacks with local variable scopes | Custom Starlette exception handlers return structured JSON |

---

## 3. Permitted & Monitored Elements (What IS Logged)

To support operational monitoring, error diagnostics, and clinical traceability, the following structured fields are permitted:

1. **Timestamp**: ISO 8601 UTC timestamp (`YYYY-MM-DDTHH:MM:SS.fffZ`).
2. **Correlation ID (`request_id`)**: Unique UUID4 assigned at the API boundary and propagated through pipeline execution.
3. **Log Severity Level**: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`.
4. **Endpoint & HTTP Method**: E.g., `POST /analyze`, `GET /health`, `POST /review/{id}/action`.
5. **Response Status Code**: HTTP integer status (e.g. `200`, `400`, `401`, `403`, `415`, `500`).
6. **Execution Duration**: Millisecond latency metrics (`pipeline_time_ms`, `total_time_ms`).
7. **High-Level Clinical State**: E.g., `status="READY_FOR_SAFETY_ANALYSIS"`, `status="REVIEW_REQUIRED"`.
8. **User Identity Reference**: Non-identifying internal user UUID (`user_id="e2b1..."`).
9. **Controlled File Metadata**: File size in bytes, declared MIME type, and SHA-256 digest.

---

## 4. Audit Trail vs. Operational Logs

MediSafe AI distinguishes between two discrete log streams:

1. **Operational Application Logs (`medisafe.api`, `medisafe.db`)**:
   - Short retention (7–30 days).
   - Formatted as single-line structured strings: `%(asctime)s [%(levelname)s] %(name)s: %(message)s`.
   - Used for telemetry, traffic monitoring, and debugging.
2. **Clinical Compliance Audit Trail (`audit_events` & `safety_audit_log.jsonl`)**:
   - Long retention (statutory medical audit requirements, e.g. 6+ years).
   - Append-only newline-delimited JSON.
   - Records discrete lifecycle milestones (`USER_REGISTERED`, `AUTH_LOGIN`, `ANALYSIS_COMPLETED`, `REVIEW_ACTIONED`).
   - Contains zero credentials or PHI.

---

## 5. Verification & Compliance Status

- Verified via `src/phase9/test_security.py` (Test 14) and `src/api/test_audit.py` (Test 02).
- Zero credentials or tokens detected in log streams across all automated validation runs.
