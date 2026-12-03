# MediSafe AI — Phase 7: Frontend / Safety Dashboard Integration Audit Report
**Date:** 2026-10-04  
**Backend Status:** Phase 6 Passed (25/25 API tests, 23/23 gates, 43 assertions passed)  
**Target:** Phase 7 Clinical Presentation & Dashboard Layer  

---

## 1. Executive Summary & Integration Boundary

Phase 7 establishes a modern, responsive, clinical-grade user interface for MediSafe AI. It consumes the validated Phase 6 FastAPI backend service and delivers intuitive medication regimen entry, file uploads, multi-stage processing visualizations, auditable safety decision displays, structured review cards, and historical audit exploration.

### Safety Invariants & Regulatory Boundaries:
1. **Frontend as Pure Presentation/Input Layer:** The frontend **never** generates clinical decisions, alters interaction severity, computes dosage risks, runs machine learning models, or claims any combination is "SAFE".
2. **Backend Sole Source of Truth:** All normalization, ontology mapping, DailyMed evidence retrieval, Phase 3 ML inference, duplicate therapy detection, and safety decisions are computed exclusively by the Phase 6 backend.
3. **Immutable Decision Semantics:** If the backend returns `REVIEW_REQUIRED`, the frontend displays `REVIEW_REQUIRED`. If the backend returns `CRITICAL`, `ADVISORY`, `REVIEW`, or `NO_DOCUMENTED_INTERACTION`, the frontend displays those exact classifications with zero reinterpretation.
4. **Mandatory Safety Disclaimer:** Prominently and persistently rendered on all input, analysis, and results surfaces.
5. **Zero Patient Identifiable Information (PII):** No real patient records are hard-coded or retained client-side. Local/demo session records are clearly labelled as system demonstration data.

---

## 2. Phase 6 API Endpoint Specifications

Base URL: Configured via `VITE_API_BASE_URL` (Default Development: `http://localhost:8000`).

| Route | Method | Content-Type | Payload / Parameters | Success Response | Error Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `/health` | `GET` | — | None | `HealthResponse` (200 OK) | 500 |
| `/analyze` | `POST` | `application/json` OR `multipart/form-data` | `AnalyzeManualRequest` OR `file: UploadFile` | `AnalyzeResponse` (200 OK) | 400, 413, 415, 422, 500 |
| `/analyze/manual` | `POST` | `application/json` | `{"input_type": "manual", "medications": ["..."]}` | `AnalyzeResponse` (200 OK) | 400, 422, 500 |
| `/analyze/file` | `POST` | `multipart/form-data` | `file`: Image (PNG, JPG, WEBP, BMP, TIFF) or PDF (max 15MB) | `AnalyzeResponse` (200 OK) | 400, 413, 415, 500 |
| `/audit/{audit_id}` | `GET` | — | `audit_id`: UUID4 path parameter | `AuditRecordResponse` (200 OK) | 404, 500 |
| `/openapi.json` | `GET` | — | None | OpenAPI 3.1 JSON Schema | — |

---

## 3. Data Contracts & Type Definitions

The frontend contracts directly reflect the authoritative schemas defined in `src/api/schemas.py`:

### A. Request Models
```typescript
export interface AnalyzeManualRequest {
  input_type: "manual";
  medications: string[];
  patient_context?: Record<string, any>;
}
```

### B. Response & Clinical Models
```typescript
export type DecisionStatus = "CRITICAL" | "ADVISORY" | "REVIEW" | "NO_DOCUMENTED_INTERACTION" | "REVIEW_REQUIRED";
export type EvidenceStatus = "KNOWN_DOCUMENTED_INTERACTION" | "NO_DOCUMENTED_INTERACTION_FOUND" | "INSUFFICIENT_EVIDENCE_UNRESOLVED";
export type ConfidenceLevel = "HIGH_CONFIDENCE" | "MODERATE_CONFIDENCE" | "LOW_CONFIDENCE_REVIEW";
export type DuplicateType = "EXACT_DUPLICATE" | "SAME_ACTIVE_INGREDIENT" | "SAME_THERAPEUTIC_CLASS";
export type ReviewItemStatus = "UNRESOLVED" | "AMBIGUOUS" | "INVALID" | "CONFLICT" | "ERROR";

export interface ReviewItem {
  candidate_id?: string;
  raw_text: string;
  status: ReviewItemStatus;
  reason: string;
  candidates: string[];
  source_page?: number;
}

export interface MedicationOccurrence {
  raw_text: string;
  candidate_drug?: string;
  strength?: string;
  frequency?: string;
  source_page?: number;
  ocr_confidence?: number;
  resolution_confidence?: number;
}

export interface ResolvedMedication {
  canonical_name: string;
  display_name?: string;
  pubchem_cid?: string;
  atc_codes: string[];
  occurrence_count: number;
  strengths: string[];
  frequencies: string[];
  has_conflict: boolean;
  requires_review: boolean;
  review_reasons: string[];
  occurrences: MedicationOccurrence[];
}

export interface PairFinding {
  pair_id: string;
  drug_a_raw: string;
  drug_b_raw: string;
  drug_a_canonical: string;
  drug_b_canonical: string;
  decision: DecisionStatus;
  confidence: ConfidenceLevel;
  evidence_status: EvidenceStatus;
  model_probability?: number;
  requires_professional_review: boolean;
  explanation_summary: string;
  clinical_evidence: string[];
  why_flagged: string[];
  uncertainty_notes: string[];
}

export interface DuplicateFinding {
  duplicate_type: DuplicateType;
  drug_a: string;
  drug_b: string;
  atc_code?: string;
  clinical_description: string;
  review_recommendation: string;
}

export interface AuditRecord {
  audit_id: string;
  timestamp_utc: string;
  engine_version: string;
  input_medications: string[];
  normalized_medications: string[];
  pair_count: number;
  critical_count: number;
  advisory_count: number;
  review_count: number;
  no_documented_interaction_count: number;
  duplicate_count: number;
  overall_status: DecisionStatus;
  requires_professional_review: boolean;
}

export interface ProcessingMetadata {
  request_id: string;
  input_type: string;
  pipeline_processing_time_ms: number;
  phase4_processing_time_ms?: number;
  total_time_ms: number;
  pages_processed: number;
}

export interface AnalyzeResponse {
  request_id: string;
  status: "READY_FOR_SAFETY_ANALYSIS" | "REVIEW_REQUIRED" | "EMPTY";
  phase4_called: boolean;
  overall_status?: DecisionStatus;
  reason?: string;
  medications_input: string[];
  canonical_medications: string[];
  resolved_medications: ResolvedMedication[];
  review_items: ReviewItem[];
  detected_issues: string[];
  pair_findings: PairFinding[];
  duplicate_findings: DuplicateFinding[];
  audit_record?: AuditRecord;
  audit_identifier?: string;
  disclaimer: string;
  processing_metadata: ProcessingMetadata;
}

export interface ErrorResponse {
  request_id: string;
  error_type: string;
  message: string;
  details?: any;
}
```

---

## 4. UI Architecture & View Hierarchy

The frontend is implemented with **React + Vite + TypeScript + Tailwind CSS** in a structured, modular hierarchy:

```
frontend/
├── index.html
├── package.json
├── vite.config.ts
├── tailwind.config.js
├── postcss.config.js
├── tsconfig.json
└── src/
    ├── main.tsx
    ├── App.tsx
    ├── index.css
    ├── types/
    │   └── api.ts             # Authoritative Phase 6 TypeScript contracts
    ├── services/
    │   └── api.ts             # Centralized API client (fetch-based with timeout & error mapping)
    ├── components/
    │   ├── Navbar.tsx         # Clean navigation header with active route tracking
    │   ├── DisclaimerBanner.tsx# Global and contextual clinical safety disclaimer
    │   ├── ProcessingOverlay.tsx# Multi-stage animated pipeline progress indicator
    │   ├── StatusBadge.tsx    # Accessible, color-and-icon distinct severity indicators
    │   ├── MedicationCard.tsx # Detailed occurrence and provenance viewer
    │   ├── FindingCard.tsx    # Evidence-backed interaction cards with rationale
    │   └── ReviewItemCard.tsx # Unresolved, ambiguous, or conflict item inspector
    └── pages/
        ├── Dashboard.tsx      # System readiness telemetry & recent analysis overview
        ├── Analyze.tsx        # Dual-tab input surface (Manual list & Document upload)
        ├── Results.tsx        # High-hierarchy clinical findings & provenance breakdown
        ├── ReviewPage.tsx     # Review-required inspection console (Phase 7 read-only)
        ├── HistoryPage.tsx    # Session audit history & transaction inspector
        └── AboutPage.tsx      # System architecture, disclaimers, and clinical principles
```

---

## 5. UI/UX Design System & Accessibility Strategy

1. **Aesthetic Direction:** Clean clinical design with slate/neutral backgrounds (`bg-slate-50`, `bg-white`), high-contrast slate typography (`text-slate-900`, `text-slate-700`), and restrained medical accents (emerald for verified/ready, indigo for navigation).
2. **Visual Hierarchy & Semantic Colors:**
   - **CRITICAL:** Rose (`bg-rose-50 text-rose-800 border-rose-300`) with AlertTriangle icon.
   - **ADVISORY:** Amber (`bg-amber-50 text-amber-800 border-amber-300`) with AlertCircle icon.
   - **REVIEW_REQUIRED / REVIEW:** Violet/Purple (`bg-purple-50 text-purple-800 border-purple-300`) with HelpCircle icon.
   - **NO_DOCUMENTED_INTERACTION:** Sky/Blue (`bg-sky-50 text-sky-800 border-sky-300`) with ShieldCheck icon.
   - *Never rely on color alone:* All statuses feature prominent text labels, accompanying icons, and accessible screen-reader titles.
3. **Responsive Breakpoints:** Fully validated across 375px (Mobile), 768px (Tablet), 1024px (Laptop), and 1440px (Desktop) without horizontal scrolling.

---

## 6. Audit Sign-off

The architecture strictly mirrors all Phase 6 public contracts, enforces complete clinical passivity in the client, and maintains 100% fidelity to Phase 4/Phase 5.6 safety boundaries.
