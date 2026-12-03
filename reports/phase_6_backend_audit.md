# MediSafe AI — Phase 6: Backend / API Integration Audit Report
**Date:** 2026-10-04  
**Pipeline Status:** Phase 4 (Validated) | Phase 5.0–5.6 (Validated: 22/22 tests PASS, 21/21 gates PASS, 49 assertions PASS, 8/8 hard safety invariants PASS)  
**Target:** Phase 6 Backend Integration via FastAPI  

---

## 1. Executive Summary

Phase 6 exposes the end-to-end validated MediSafe AI pipeline via an enterprise-grade, production-structured **FastAPI** backend service.

### Fundamental Safety Directives
1. **Zero Clinical Alteration:** The API layer is strictly an interface and orchestration boundary. It contains **zero** clinical decision algorithms, ML inference alterations, dosage heuristics, or diagnostic interpretations.
2. **Immutable Phase 4 Engine:** The Phase 4 `SafetyEngine` remains unchanged and authoritative for interaction classification, ML probability assessment, uncertainty grading, duplicate therapy detection, and audit logging.
3. **Immutable Phase 5 Pipeline:** The Phase 5.6 `DocumentIngestionPipeline` remains unchanged and authoritative for OCR, candidate token extraction, candidate normalization against the master drug ontology, and prescription aggregation.
4. **Mandatory Safety Boundary Gate:**
   $$\text{PrescriptionInput} \xrightarrow{\text{Phase 5.6}} \text{PrescriptionMedicationList} \xrightarrow[\text{phase4\_eligible?}]{\text{to\_phase4\_input()}} \text{Phase 4 SafetyEngine}$$
   - Direct invocation of Phase 4 with unnormalized strings is **strictly forbidden**.
   - If `processing_complete == False` or `phase4_eligible == False`, the pipeline **must not** call Phase 4. It returns an HTTP 200 structured clinical review payload (`status="REVIEW_REQUIRED"`).
   - Under no circumstances is a normal clinical ambiguity or unresolved entity treated as an HTTP 500 server crash.
5. **Zero External AI / LLM Dependencies:** The system operates entirely offline on local deterministic ontologies, local HistGradientBoosting ML, local EasyOCR, and PyMuPDF.

---

## 2. Current Architecture & Existing Public Interfaces

```
Client (Web / Mobile / EHR / Postman)
    │  (HTTP POST / JSON or multipart/form-data)
    ▼
FastAPI Application Layer (`src/api/app.py`)
    │
    ├── Request Tracing & Security (UUID4 Request ID, CORS validation)
    ├── Input Sanitization & File Integrity Guard (Magic byte check, 15MB limit)
    ▼
MediSafe Ingestion Pipeline (`src/ocr/ingestion.py: DocumentIngestionPipeline`)
    │
    ├── Manual List / Image File / PDF File
    ├── PyMuPDF Text Layer / Local EasyOCR Engine
    ├── Medication Candidate Extractor (`src/ocr/medication_extractor.py`)
    ├── Candidate Normalizer (`src/ocr/normalizer.py` against 3,346 master catalog)
    └── Prescription Aggregator (`src/ocr/aggregator.py`)
    │
    ▼
PrescriptionMedicationList
    │
    ├── Gating Condition: (processing_complete == True) AND (phase4_eligible == True)
    │
    ├── [FAIL] ──► Structured REVIEW_REQUIRED Response (HTTP 200, phase4_called=False)
    │
    └── [PASS] ──► to_phase4_input() -> List[str] (Canonical Names Only)
                      │
                      ▼
               SafetyEngine (`src/safety/safety_engine.py`)
                      │
                      ├── DailyMed Evidence Lookup (`src/safety/evidence.py`)
                      ├── Phase 3 HistGradientBoosting ML (`src/safety/ml_predictor.py`)
                      ├── Uncertainty Engine (`src/safety/uncertainty.py`)
                      ├── Duplicate Therapy Checker (`src/safety/duplicate_checker.py`)
                      ├── Decision Engine (`src/safety/decision_engine.py`)
                      ├── Clinical Explanation Engine (`src/safety/explanation.py`)
                      └── Append-Only Audit Logger (`src/safety/audit.py`)
                      │
                      ▼
               Structured SafetyAnalysisResponse
                      │
                      ▼
Client Response (Preserving Phase 4 results + Ingestion Metadata + Disclaimer)
```

### Exact Public Interfaces Audited

#### A. DocumentIngestionPipeline (`src/ocr/ingestion.py`)
```python
class DocumentIngestionPipeline:
    def __init__(
        self,
        ocr_engine: Optional[OCREngine] = None,
        medication_extractor: Optional[MedicationExtractor] = None,
        candidate_normalizer: Optional[CandidateNormalizer] = None,
        aggregator: Optional[PrescriptionAggregator] = None
    )
    
    @property
    def ocr_engine(self) -> OCREngine  # Lazy-initialized CPU EasyOCR
    
    def ingest(self, prescription_input: PrescriptionInput) -> PrescriptionMedicationList
    def ingest_manual(self, medications: List[str], prescription_id: Optional[str] = None) -> PrescriptionMedicationList
    def ingest_file(self, file_path: Union[str, Path], prescription_id: Optional[str] = None) -> PrescriptionMedicationList
```

#### B. PrescriptionMedicationList (`src/ocr/aggregator.py`)
```python
@dataclass
class PrescriptionMedicationList:
    prescription_id: str
    resolved_medications: List[ResolvedMedication]
    unresolved_medications: List[MedicationCandidate]
    ambiguous_medications: List[MedicationCandidate]
    invalid_medications: List[MedicationCandidate]
    generated_pairs: List[MedicationPairItem]
    overall_status: PrescriptionStatus  # EMPTY | PARTIAL_REVIEW | READY_FOR_SAFETY_ANALYSIS
    resolution_complete: bool
    phase4_eligible: bool
    requires_review: bool
    review_reasons: List[str]
    summary: Optional[PrescriptionSummary]
    processing_complete: bool
    page_count: int
    source_type: Optional[str]
    errors: List[str]
    warnings: List[str]

    def to_phase4_input(self) -> List[str]:
        """Raises ValueError if not self.phase4_eligible or not self.processing_complete."""
```

#### C. SafetyEngine (`src/safety/safety_engine.py`)
```python
class SafetyEngine:
    def __init__(
        self,
        drug_master_path: Optional[Path] = None,
        outcomes_csv_path: Optional[Path] = None,
        model_dir: Optional[Path] = None,
        features_csv_path: Optional[Path] = None,
        audit_log_path: Optional[Path] = None
    )
    
    def analyze_pair(self, drug_a_raw: str, drug_b_raw: str) -> SafetyFinding
    def analyze_medications(
        self,
        medications: List[str],
        patient_context: Optional[Dict[str, Any]] = None
    ) -> SafetyAnalysisResponse
```

#### D. Safety Schemas & Audit Structures (`src/safety/schemas.py`, `src/safety/audit.py`)
- `SafetyAnalysisResponse`: `analysis_id`, `engine_version`, `timestamp_utc`, `overall_status`, `medications_input`, `medications_normalized`, `findings`, `duplicates`, `audit_record`, `requires_professional_review`, `regulatory_disclaimer`.
- `SafetyFinding`: `pair_id`, `drug_a_raw`, `drug_b_raw`, `drug_a_canonical`, `drug_b_canonical`, `decision` (CRITICAL, ADVISORY, REVIEW, NO_DOCUMENTED_INTERACTION), `confidence`, `evidence_status`, `model_probability`, `explanation`, `evidence_finding`, `ml_prediction`, `uncertainty`.
- `AuditRecord`: `audit_id`, `timestamp_utc`, `engine_version`, `input_medications`, `normalized_medications`, counts, `overall_status`, persisted to `data/metadata/safety_audit_log.jsonl`.

---

## 3. Required API Boundaries & Route Design

The project backend will be organized under `src/api/` with strict modularity:

```
src/api/
├── __init__.py
├── app.py              # FastAPI factory, lifespan, CORS, error handlers, OpenAPI config
├── schemas.py          # Strict Pydantic models for API request/response
├── dependencies.py     # Singleton injectors for DocumentIngestionPipeline and SafetyEngine
└── routes/
    ├── __init__.py
    ├── health.py       # GET /health
    ├── analyze.py      # POST /analyze, POST /analyze/manual, POST /analyze/file
    └── audit.py        # GET /audit/{audit_id}
```

### Endpoints Specification

| Route | Method | Content-Type | Purpose | Clinical Safety Notes |
| :--- | :--- | :--- | :--- | :--- |
| `/health` | `GET` | `application/json` | Liveness and component availability probe | Returns service status, Phase 4 & Phase 5 readiness. **Does NOT run clinical inference** or leak filesystem paths. |
| `/analyze` | `POST` | `application/json` OR `multipart/form-data` | Unified regimen safety analysis | Auto-routes JSON manual requests or multipart document uploads. |
| `/analyze/manual` | `POST` | `application/json` | Explicit manual list endpoint | Validates list of drug strings $\rightarrow$ Ingestion $\rightarrow$ Phase 4 if eligible. |
| `/analyze/file` | `POST` | `multipart/form-data` | Explicit file upload endpoint | Validates image/PDF $\rightarrow$ Ingestion $\rightarrow$ Phase 4 if eligible. |
| `/audit/{audit_id}`| `GET` | `application/json` | Tamper-evident transaction retrieval | Retrieves JSONL record for clinical review. |
| `/docs`, `/openapi.json` | `GET` | `text/html`, `application/json` | OpenAPI documentation | Full contract definition with clinical safety disclaimers. |

---

## 4. Phase 5 $\rightarrow$ Phase 4 Handoff Contract

The API layer enforces a strict two-stage execution gate:

```
                    ┌─────────────────────────┐
                    │ Prescription Input      │
                    └────────────┬────────────┘
                                 │
                                 ▼
                    ┌─────────────────────────┐
                    │ DocumentIngestionPipeline│
                    └────────────┬────────────┘
                                 │
                                 ▼
                    ┌─────────────────────────┐
                    │PrescriptionMedicationList│
                    └────────────┬────────────┘
                                 │
                 Is processing_complete == True
                 AND phase4_eligible == True ?
                                 │
                 ┌───────────────┴───────────────┐
                 │                               │
              [ YES ]                         [ NO ]
                 │                               │
                 ▼                               ▼
      to_phase4_input()           Construct Review Response:
   Returns canonical names        - status: "REVIEW_REQUIRED" or "EMPTY"
                 │                - phase4_called: False
                 ▼                - reason: Aggregated review reasons
      SafetyEngine.analyze()      - medications: Extracted candidates
                 │                - review_items: Unresolved/ambiguous/conflicts
                 ▼                               │
      Return Safety Analysis ◄───────────────────┘
```

### Safety Gate Rules:
1. `phase4_eligible` is `False` if any candidate is `AMBIGUOUS`, `UNRESOLVED`, or `INVALID`.
2. `phase4_eligible` is `False` if there are conflicting strengths or frequencies for the same drug.
3. `processing_complete` is `False` if document rendering or text extraction fails on any page.
4. When `phase4_eligible == False`, `to_phase4_input()` is **NEVER** called (calling it would raise `ValueError`).
5. The API converts this state into a structured HTTP 200 payload with `phase4_called = False`. It **never** returns HTTP 500 for expected review conditions.

---

## 5. Security, Input Sanitization & Error Handling

### Upload Controls
- **Maximum File Size:** Bounded at **15 MB** (`MAX_UPLOAD_SIZE = 15 * 1024 * 1024`). Files exceeding this receive HTTP 413 (Payload Too Large).
- **Allowed Extensions:** `.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`, `.tiff`, `.pdf`. Unsupported extensions receive HTTP 415 (Unsupported Media Type).
- **Magic Byte Validation:** Checks true file header magic numbers before reading content:
  - PDF: `%PDF-`
  - PNG: `\x89PNG\r\n\x1a\n`
  - JPG: `\xff\xd8\xff`
  - WEBP: `RIFF....WEBP`
  - BMP: `BM`
  - TIFF: `II*\x00` or `MM\x00*`
- **Safe Temp File Handling:** Uploaded files are written to unique temp files using `uuid4` prefixes in a controlled temporary directory.
- **Guaranteed Cleanup:** Files are unlinked in `finally` blocks.
- **Zero Permanent Storage:** Phase 6 does not retain uploaded patient files.

### Error Handling & Stack Trace Protection
- Custom exception handlers intercept:
  - `RequestValidationError` / `HTTPException` $\rightarrow$ Return clean, structured error responses (`request_id`, `error_type`, `message`).
  - Unhandled exceptions $\rightarrow$ Logged internally; client receives clean HTTP 500 with `request_id` and generic safe message. **No Python tracebacks or paths leaked.**

### CORS Configuration
- Configured via environment variable `MEDISAFE_ALLOWED_ORIGINS` (defaults: `http://localhost:5173,http://localhost:3000`).
- Strict prohibition: `allow_origins=["*"]` is **never** used in conjunction with `allow_credentials=True`.

### Request Tracing vs. Clinical Provenance
- **API Request ID:** Fresh UUID4 generated per incoming HTTP request (`request_id`). Used strictly for request tracing, debugging, and audit association.
- **Clinical Provenance ID:** Retained as deterministic UUID5 from Phase 5 (`input_id`, `candidate_id`, `pair_id`).

---

## 6. Dependency Audit

### Already Verified & Available in Environment:
- Python 3.13.5 (AMD64)
- PyTorch 2.11.0+cpu
- scikit-learn 1.9.1
- numpy 2.2.5
- joblib 1.5.3
- Pillow 12.2.0
- OpenCV 5.0.0
- EasyOCR 1.7.2
- PyMuPDF 1.28.2 (`pymupdf` / `fitz`)

### Backend Dependencies to Verify / Install:
- `fastapi` ($\ge 0.110.0$)
- `uvicorn[standard]` ($\ge 0.28.0$)
- `pydantic` ($\ge 2.6.0$)
- `python-multipart` ($\ge 0.0.9$) (for form-data file uploads)
- `httpx` ($\ge 0.27.0$) (required by FastAPI `TestClient`)

---

## 7. Audit Sign-off

The architecture strictly adheres to all safety, structural, and interface invariants of Phase 4 and Phase 5.6. Development of `src/api/` can proceed safely.
