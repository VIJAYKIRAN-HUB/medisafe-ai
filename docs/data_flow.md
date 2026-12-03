# MediSafe AI — Complete End-to-End Clinical Data Flow

```
[ INPUT ]
    │ (Manual text list OR Digital PDF / Image file upload)
    ▼
[ OCR & DOCUMENT INGESTION ] (Phase 5.6 - Deterministic & PyTorch OCR)
    │ PyMuPDF (digital text) or EasyOCR (scanned raster fallback)
    ▼
[ CANDIDATE EXTRACTION ] (Phase 5.6 - Deterministic Regex & NLP)
    │ Segmentation of drug names, strengths, frequencies, and page numbers
    ▼
[ NORMALIZATION ] (Phase 5.6 - Deterministic Trie & Jaro-Winkler)
    │ Resolution against 3,346 master pharmaceutical catalog entities
    ▼
[ PRESCRIPTION AGGREGATION ] (Phase 5.6 - Deterministic Provenance)
    │ Occurrence counting, frequency merge, and conflict detection
    ▼
[ SAFETY GATE CHECK ] ──(phase4_eligible == False)──► [ REVIEW QUEUE ]
    │ (phase4_eligible == True)                           │
    ▼                                                     ▼
[ PHASE 4 SAFETY ENGINE ] (Phase 4 - Hybrid AI)     [ HUMAN REVIEW ]
    ├─► Authoritative DailyMed Census (17,042 Pairs)      │ (Licensed Pharmacist
    ├─► ML Classifier (HistGB 23-Feature Vector)          │  Confirmed/Dismissed)
    ├─► Deterministic Duplicate & Class Checker           │
    └─► Deterministic Uncertainty Classifier              ▼
    │                                              [ ADDITIVE ACTION ]
    ▼                                                     │
[ CLINICAL PAIR FINDINGS ]                                │
    │ (CRITICAL, ADVISORY, REVIEW, NO_INTERACTION)        │
    ▼                                                     ▼
[ TRANSACTIONAL PERSISTENCE ] ◄───────────────────────────┘
    │ (Atomic commit to PostgreSQL: analyses, medications, findings, reviews)
    ▼
[ APPEND-ONLY AUDIT LOG ] (Dual-write DB + JSONL)
```

---

## 1. Classification of Pipeline Components

| Pipeline Stage | Operating Phase | Methodology | Deterministic vs. AI | Clinical Function |
| :--- | :---: | :--- | :---: | :--- |
| **Document Ingestion** | Phase 5.6 | PyMuPDF text layer + EasyOCR CPU | Hybrid | Extracts character segments from PDF/images without hallucinating text |
| **Candidate Extraction**| Phase 5.6 | Regex heuristics + tokenization | Deterministic | Identifies drug candidates, strengths, and dosage intervals |
| **Drug Normalization** | Phase 5.6 | Master ontology lookup (3,346 entities) | Deterministic | Maps brand/generic variants to canonical lowercase strings |
| **Prescription Aggregator**| Phase 5.6| Set union & conflict scoring | Deterministic | Gates Phase 4 handoff; detects multi-page conflicts |
| **Authoritative Evidence**| Phase 4 | DailyMed FDA Census (17,042 pairs) | Authoritative | Direct census lookup for established drug-drug interactions |
| **Safety Classifier** | Phase 4 | HistGradientBoosting (23 features) | Machine Learning | Evaluates unobserved drug pairs across feature interactions |
| **Uncertainty Engine** | Phase 4 | Entity sparsity & margin analysis | Deterministic | Flags low-confidence predictions for mandatory clinical review |
| **Duplicate Therapy** | Phase 4 | ATC code & canonical equality | Deterministic | Alerts on same-class or identical medication co-administration |
| **Relational Persistence**| Phase 8 | PostgreSQL 16+ via SQLAlchemy 2.0 | Deterministic | Persists immutable findings and lifecycle provenance |
| **Human Review** | Phase 8 | Human-in-the-Loop Pharmacist review | Human Intelligence| Records additive clinical decisions without mutating AI findings |
| **Compliance Audit** | Phase 8 | Append-only event store | Deterministic | Tamper-evident record of all system events and actor decisions |

---

## 2. Invariance & Non-Destructive Principles

1. **Clean String Handoff (`to_phase4_input()`)**: Phase 4 never receives unparsed OCR strings, dosage frequencies, or patient context. It receives strictly lowercase canonical drug strings that successfully passed the Phase 5.6 safety gate.
2. **AI Finding Immutability**: When a pharmacist reviews an unresolved candidate or flags a finding, the original Phase 4 output in `findings` remains 100% intact. The human review decision is recorded separately in `review_actions` to preserve complete regulatory traceability.
