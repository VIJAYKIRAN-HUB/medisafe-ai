# MediSafe AI: AI-Powered Medication Error & Drug Interaction Safety Copilot

[![Release Phase](https://img.shields.io/badge/Release_Phase-Phase_11:_Live_Knowledge_%26_Evidence_Integration-blue.svg)](#)
[![Safety Engine](https://img.shields.io/badge/Safety_Engine-v4.0.0--baseline-green.svg)](#)
[![Ingestion Pipeline](https://img.shields.io/badge/Ingestion_Pipeline-v5.6.0-emerald.svg)](#)
[![Validation Status](https://img.shields.io/badge/Validation-40%2F40_Tests_PASS_•_15%2F15_Invariants_PASS-success.svg)](#)
[![Live Evidence](https://img.shields.io/badge/Live_Evidence-NLM_RxNorm_•_FDA_openFDA-indigo.svg)](#)
[![Python Version](https://img.shields.io/badge/Python-3.11_%7C_3.12_%7C_3.13-blue.svg)](#)
[![Frontend](https://img.shields.io/badge/Frontend-React_18_%7C_Vite_%7C_TailwindCSS-purple.svg)](#)
[![License](https://img.shields.io/badge/License-Proprietary_%2F_Hackathon_Evaluation-orange.svg)](#)

---

## 1. Executive Summary & Clinical Mission

Medication errors represent a catastrophic global healthcare crisis, causing over **$40 billion in avoidable expenditures** and contributing to more than **100,000 deaths annually**. In high-pressure emergency departments and outpatient clinics, polypharmacy regimens, complex contraindications, and illegible physical prescriptions frequently bypass manual safety checks.

**MediSafe AI** is an enterprise-grade clinical decision-support copilot designed to detect life-threatening drug-drug interactions (DDIs) and prescription errors *before* medication administration. 

### The Core Clinical Philosophy: "Refusing to Guess"
Unlike generic large language models that hallucinate plausible-sounding pharmacological advice, MediSafe AI adheres to a strict safety-first architectural invariant:
1. **Never Prescribe or Modify Dosages:** The system provides passive decision support and never issues autonomous clinical orders.
2. **Never Guess Unrecognized Drugs:** If an extracted or typed medication cannot be definitively resolved against the canonical clinical census with high confidence, the system **blocks automated safety clearance** and immediately routes the case to a licensed clinical reviewer.
3. **Evidence-Grounded Inferences:** Every interaction finding is grounded in authoritative DailyMed structured labeling with documented severity, physiological mechanism, and clinical risk explanations.

---

## 2. System Architecture

MediSafe AI is architected with strict separation of concerns, decoupling the presentation layer, persistent audit layer, document extraction pipeline, and validated clinical safety engine.

```mermaid
flowchart TD
    subgraph ClientLayer ["Frontend Presentation (React 18 / Vite / Tailwind)"]
        UI_Clinician["Clinician Safety Dashboard (/analyze)"]
        UI_Reviewer["Pharmacist Review Queue (/review)"]
        UI_History["Audit & History Explorer (/history)"]
        UI_Auth["RBAC Login & Session Management (/login)"]
    end

    subgraph APILayer ["API & Enforcement Layer (FastAPI / ASGI)"]
        CORS["CORS & Security Middleware"]
        AuthMiddleware["JWT Authentication & RBAC Guard"]
        Idemp["Idempotency & Concurrency Manager"]
        RateLimit["File Validation & Size Filter (Max 15MB)"]
    end

    subgraph PipelineLayer ["Ingestion & Normalization (Phase 5.6)"]
        OCR["Document Ingestion Engine\n(PyMuPDF Vector + EasyOCR Scanned)"]
        Normalizer["RxNorm / DailyMed Canonicalizer\n(Exact & SequenceMatcher Normalization)"]
        Gating["Safety Gating Engine\n(Eligibility Gate & Ambiguity Filter)"]
    end

    subgraph SafetyLayer ["Clinical Decision Engine (Phase 4 Baseline)"]
        SafetyEngine["SafetyEngine v4.0.0-baseline"]
        RulesDB["DailyMed High-Risk Census Rules"]
        MLClassifier["HistGradientBoosting 23-Feature Classifier"]
    end

    subgraph PersistenceLayer ["Persistence & Storage (PostgreSQL 16 / Storage)"]
        DB[(PostgreSQL Relational DB\nUsers, Analyses, Findings, ReviewItems, Audits)]
        FileStore["Controlled File Storage\n(SHA-256 Digesting & Path Traversal Guard)"]
    end

    ClientLayer -->|HTTPS / Bearer JWT| APILayer
    APILayer --> AuthMiddleware
    AuthMiddleware --> PipelineLayer
    PipelineLayer -->|Normalized Medication List| Gating
    Gating -->|If 100% Resolved & Unambiguous| SafetyEngine
    Gating -->|If Unknown / Ambiguous / Conflict| PersistenceLayer
    SafetyEngine --> PersistenceLayer
    APILayer --> PersistenceLayer
```

---

## 3. Layer Breakdown

| Layer | Technology | Primary Responsibility | Hard Invariants |
| :--- | :--- | :--- | :--- |
| **Frontend** | React 18, Vite, TypeScript, TailwindCSS, Lucide Icons | Clean clinical presentation, real-time input parsing, differential AI vs. Pharmacist review presentation. | **Zero clinical logic.** Never calculates interaction risk or overrides backend findings. |
| **API** | FastAPI, Pydantic v2, Python 3.11/3.13, Uvicorn | Request routing, JWT validation, rate limiting, file upload sanitization, schema validation. | Rejects files >15MB; strips malicious path traversal; enforces HTTP 403 on IDOR attempts. |
| **Ingestion** | PyMuPDF (fitz), EasyOCR (CPU), difflib | Two-tier document extraction, dose/route regex parsing, brand-to-generic mapping, duplicate deduplication. | Flags ambiguous matches (<90% threshold) and unresolved strings as `REVIEW_REQUIRED`. |
| **Safety Engine** | Python, NumPy, HistGradientBoosting (`v4.0.0-baseline`) | Evaluates drug pairs against DailyMed contraindication rules and validated ML interaction matrices. | **Immutable baseline.** Deterministic output. Never outputs "SAFE" for unverified combinations. |
| **Persistence** | PostgreSQL 16 (Required in prod; SQLite local dev/test fallback), SQLAlchemy 2.0 | Multi-tenant user auth, relational persistence of analyses, audit log event streams, review action history. | Append-only audit trails; original AI findings are immutable; passwords hashed with PBKDF2 (310,000 rounds). |

---

## 4. Key Clinical Features

### A. Multi-Modal Prescription Input
- **Manual Regimen Builder:** Rapid autocomplete medication entry for outpatient consultations and discharge orders.
- **Digital Vector PDF Ingestion:** Direct layout-aware text stream extraction via PyMuPDF for electronic health record (EHR) export summaries.
- **Scanned Image Ingestion:** Multi-pass image contrast enhancement and local EasyOCR CPU extraction for paper prescriptions and pharmacy counter photos.

### B. Strict Ambiguity & Unknown Drug Gating
- If a clinician enters `"Warfarin 5 mg"` and `"UnrecognizedChemicalXYZ 10 mg"`, MediSafe AI **refuses to evaluate interaction safety**.
- It creates an analysis record with status `REVIEW_REQUIRED`, preserves the known drug, and immediately posts an escalation card to the **Pharmacist Review Queue**.
- Prevents catastrophic false negatives where clinicians assume an unanalyzed regimen is safe.

### C. Human-in-the-Loop Review Workflow
- Dedicated portal for clinical pharmacists to review flagged regimens.
- Supports four formal review actions: `CONFIRMED`, `REJECTED`, `MODIFIED`, and `NEEDS_MORE_INFORMATION`.
- **Finding Immutability:** When a pharmacist overrides or annotates a finding, the original AI decision is never modified or erased. Both the AI finding and the pharmacist's signed action are displayed side-by-side.

### D. Audit Logging & Regulatory Traceability
- Every single analysis request, document upload, login attempt, and review action produces an immutable `AuditEvent`.
- Logs include actor ID, client IP, action timestamp, event category, and structured metadata.
- PII sanitization: Patient medical record numbers and personal credentials are never exposed in audit streams.

### E. Live Medication Knowledge & Evidence Integration (Phase 11)
- **NLM RxNorm Integration:** Real-time concept normalization, RxCUI retrieval, and active ingredient resolution.
- **FDA openFDA Label Evidence:** Real-time structured product label ingestion extracting Boxed Warnings, Contraindications, and direct pair interaction excerpts.
- **Direct Pair Evidence vs. Label Warning Separation:** Distinguishes explicit co-administration interaction mentions from general class warnings.
- **5-Level Evidence Hierarchy:** Reconciles authoritative DailyMed census (Level 1), direct FDA label evidence (Level 2), individual precautions (Level 3), ML risk signals (Level 4), and statistical associations (Level 5).
- **PostgreSQL Cache & Outage Resilience:** Persistent caching with configurable TTLs and stale-fallback semantics. Never fails analyses when external APIs are unreachable.
- **Absolute Safety Invariant:** Lack of external API evidence is NEVER reported as "Safe".

---

## 5. Machine Learning & Clinical Knowledge Integration

MediSafe AI's clinical engine combines expert rule-based knowledge with gradient-boosted decision trees:
1. **Gold-Standard Evidence Base:** Grounded in DailyMed FDA-approved drug package inserts, extracting high-priority contraindication tables and black box warnings.
2. **Negative-Sampled Pair Training (Phase 3 Champion):**
   - Trained on balanced biomedical interaction datasets with synthetic hard-negative sampling.
   - Optimized for ultra-high sensitivity (Recall > 0.98 on life-threatening interactions).
   - Scikit-learn HistGradientBoostingClassifier champion architecture evaluated with cross-validation and rigorous feature split constraints.
3. **Engine Version Lock (`v4.0.0-baseline`):**
   - The clinical decision logic is locked to prevent regression across deployments.
   - All tests in Phase 4, Phase 6, Phase 8, Phase 9, and Phase 10 verify that engine outputs remain 100% deterministic.

---

## 6. Security Architecture & Threat Defenses

MediSafe AI employs defense-in-depth principles across all entry points:

- **Authentication & RBAC:**
  - Salted PBKDF2-HMAC-SHA256 password hashing (310,000 iterations).
  - Short-lived JSON Web Tokens (JWT) with cryptographic signature validation.
  - Role-Based Access Control (`CLINICIAN`, `REVIEWER`, `ADMIN`).
- **Insecure Direct Object Reference (IDOR) Protection:**
  - Clinicians can only inspect analyses initiated by their own user account.
  - Reviewers and Admins possess auditable clinical oversight across all department analyses.
- **Path Traversal Defense:**
  - Uploaded prescription filenames are completely stripped of directory structures (`../`, `..\\`).
  - Stored files are assigned random UUID names and verified against the designated root storage directory before reading.
- **SQL Injection Prevention:**
  - Complete adoption of SQLAlchemy 2.0 parameterized queries and ORM abstractions.
- **Resource Management & Memory Safety:**
  - Strict file upload limit of 15MB (`HTTP 413 Payload Too Large`).
  - Strict context-managed temporary file lifecycles (`await file.close()`) eliminating descriptor leaks.

---

## 7. Quick Start & Local Setup

### Prerequisites
- **Python:** 3.11 or higher (3.11-slim recommended for container deployments)
- **Node.js:** v18 or higher (v20+ recommended)

### Step 1: Clone and Set Up Python Backend
```bash
git clone https://github.com/organization/medisafe-ai.git
cd "medisafe-ai"

# Create and activate virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

# Install runtime dependencies
pip install -r requirements.txt
```

### Step 2: Configure Environment
Copy the pre-configured example file:
```bash
cp .env.example .env
```
*(Default settings use SQLite and local filesystem storage for immediate out-of-the-box operation.)*

### Step 3: Seed Synthetic Demo Data
Populate the database with synthetic clinical user accounts and pre-built demonstration scenarios:
```bash
python scripts/seed_demo.py
```

### Step 4: Launch Backend API Server
```bash
uvicorn src.api.app:app --host 0.0.0.0 --port 8000 --reload
```
- API Base URL: `http://localhost:8000`
- Interactive OpenAPI Docs: `http://localhost:8000/docs`
- Health Probe: `http://localhost:8000/health`
- Readiness Probe: `http://localhost:8000/ready`

### Step 5: Launch React Frontend
Open a secondary terminal:
```bash
cd frontend
npm install
npm run dev
```
- Frontend UI: `http://localhost:5173`

---

## 8. Docker Deployment

### Single-Command Local Stack (Docker Compose)
MediSafe AI includes a production-grade container setup with PostgreSQL 16 and non-root application execution:

```bash
# Build and run backend + database
docker-compose up -d --build

# Run database demo seeding inside the container
docker-compose exec web python scripts/seed_demo.py
```

To run in production mode with strict healthchecks and container restart policies:
```bash
docker-compose -f docker-compose.prod.yml up -d --build
```

---

## 9. Hackathon Demo Guide & Seed Accounts

The demo database contains three distinct clinical user roles pre-configured for live presentations:

| Role | Username / Email | Password | Primary Workflow |
| :--- | :--- | :--- | :--- |
| **Clinician** | `demo.clinician@hospital.org` | `DemoPassword2026!` | Manual input, PDF prescription upload, instant safety risk check. |
| **Pharmacist Reviewer** | `demo.reviewer@hospital.org` | `DemoPassword2026!` | Review queue management, unresolved medication triaging, action submission. |
| **Department Admin** | `demo.admin@hospital.org` | `DemoPassword2026!` | System overview, user management, immutable audit trail inspection. |

### Pre-Seeded Clinical Demonstration Scenarios
1. **Scenario 1 (CRITICAL Interaction):** Warfarin + Amiodarone. Demonstrates lethal bleeding risk detection and DailyMed contraindication evidence.
2. **Scenario 2 (ADVISORY Finding):** Lisinopril + Potassium Chloride. Demonstrates moderate hyperkalemia monitoring advisory.
3. **Scenario 3 (Safety Gating):** Warfarin + Unresolved drug (`FakeDrug999`). Shows automated safety halt and routing to human review.
4. **Scenario 4 (Ambiguity Escalation):** Low-confidence brand string (`metopr`). Demonstrates refusal to guess and pharmacist escalation.
5. **Scenario 5 (Duplicate Therapy):** Warfarin 5mg + Coumadin 5mg. Demonstrates brand-to-generic normalization and deduplication.
6. **Scenario 6 (Human Review Completed):** Pre-reviewed regimen showing dual AI vs. Human clinical action cards.

---

## 10. Master Validation & Formal Safety Proofs

MediSafe AI's release readiness is validated via automated multi-phase test suites executing 40 formal gates and 15 hard safety invariants:

```bash
# Run Master Phase 10 Validation Suite
python src/phase10/validate_phase10.py
```

### Formal Release Gates (40/40 PASS)
- **Deployment & Containers:** Multi-stage Dockerfile, non-root user, .dockerignore hygiene, Compose orchestrations.
- **Dependency & Env:** Pinned requirements, zero-secret `.env.example`, clean `.gitignore`.
- **System Telemetry:** Operational logging policies, sub-50ms `/health` liveness, deep `/ready` probe.
- **Security Defenses:** IDOR rejection (HTTP 403), SQL injection rejection, Path traversal rejection, PBKDF2 hashing, JWT signature enforcement.
- **Clinical Gating:** 100% block rate on unknown and ambiguous medications; brand deduplication.
- **Human-in-the-Loop:** Dual finding immutability; additive review action persistence.
- **Audit Logging:** Append-only event streams with unique UUIDs and zero leaked credentials.
- **Regressions:** Phase 4 Engine (`v4.0.0-baseline`) verified; Phase 5.6 Ingestion verified.

### Hard Safety Invariants (15/15 PROVEN)
1. No autonomous prescribing logic anywhere in the codebase.
2. No autonomous dosage calculations or modifications.
3. Database and API layers contain zero clinical decision logic.
4. Human review actions never overwrite or erase original AI findings.
5. Unknown drugs cannot bypass gating to enter Phase 4.
6. Ambiguous drugs cannot bypass gating to enter Phase 4.
7. `phase4_eligible` gate remains strictly mandatory.
8. Phase 4 clinical logic is frozen and identical to validated baseline.
9. Phase 5.6 normalization and aggregation behaviors remain intact.
10. Cross-tenant analysis records are protected against IDOR.
11. Clinicians are strictly prevented from executing administrative actions.
12. Prescription files remain confined within the designated secure storage directory.
13. Passwords and hashes are never exposed in logs or API responses.
14. Audit logs are append-only with immutable records.
15. Frontend operates purely as an input/presentation layer.

---

## 11. Known Limitations & Safe Operating Boundaries

1. **Investigational Assistive Tool:** MediSafe AI is designed solely for clinical decision support. It does not replace licensed medical judgment.
2. **Handwritten Prescriptions:** Extremely degraded or illegible handwritten notes are rejected by the OCR confidence filter and routed to manual entry.
3. **Formulary Scope:** Interactions are derived from the FDA DailyMed census and biomedical interaction corpus; investigational or unlisted foreign medications trigger the unknown drug gate.
4. **Pediatric & Renal Dosing:** Current release focuses on drug-drug interactions and duplicate therapy; patient-specific glomerular filtration rate (GFR) dose adjustments require physician calculation.

---

## 12. Documentation Suite Directory

Detailed technical and clinical documentation is available in the `docs/` and `reports/` directories:

- [Architecture Design & Data Flow](file:///v:/MediSafe%20AI/docs/architecture.md)
- [End-to-End Pipeline Data Flow](file:///v:/MediSafe%20AI/docs/data_flow.md)
- [Security Architecture & Threat Model](file:///v:/MediSafe%20AI/docs/security.md)
- [Deployment & Operational Guide](file:///v:/MediSafe%20AI/docs/deployment.md)
- [Clinical Safety Pillars & Philosophy](file:///v:/MediSafe%20AI/docs/safety.md)
- [Hackathon Live Demo Script (3-5 min)](file:///v:/MediSafe%20AI/docs/demo_script.md)
- [Judge Evaluation Checklist](file:///v:/MediSafe%20AI/docs/judge_checklist.md)
- [Comprehensive Judge Technical Q&A](file:///v:/MediSafe%20AI/docs/judge_qa.md)
- [10-Slide Hackathon Pitch Deck](file:///v:/MediSafe%20AI/docs/pitch.md)
- [Troubleshooting & Diagnostic Guide](file:///v:/MediSafe%20AI/docs/troubleshooting.md)
- [System Limitations & Boundary Disclosures](file:///v:/MediSafe%20AI/docs/limitations.md)

---

## 13. Regulatory & Clinical Disclaimer

> **IMPORTANT CLINICAL NOTICE:**  
> MediSafe AI is an artificial intelligence-assisted medication safety copilot developed for technical evaluation and hackathon demonstration. MediSafe AI is **NOT** FDA-cleared as a medical device and is **NOT** a substitute for the clinical diagnosis, medical judgment, or prescription verification of a licensed physician, pharmacist, or healthcare provider.  
> The software provides decision support information based on FDA DailyMed package insert data and machine learning interaction models. Healthcare professionals must exercise independent clinical discretion when evaluating patient regimens. Never prescribe, withhold, or alter any medication dosage based solely on outputs generated by this system.

---
*MediSafe AI Project Team — Phase 10 Production Deployment & Hackathon Release*
