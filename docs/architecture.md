# MediSafe AI — System Architecture & Technical Design

```mermaid
flowchart TD
    subgraph Client ["Client Presentation Layer"]
        UI["React 18 + Vite 5 SPA"]
        Tailwind["Tailwind CSS + Lucide UI"]
        State["Session & Auth Token Store"]
    end

    subgraph API ["Application Services (FastAPI 0.115+)"]
        Router["FastAPI Application Factory"]
        AuthModule["Auth & RBAC Service (PBKDF2 / JWT)"]
        FileService["FileStorageService (SHA-256 UUIDs)"]
        Lifespan["Lifecycle & Pre-warmed Singletons"]
    end

    subgraph Ingestion ["Phase 5.6 Ingestion Pipeline"]
        PyMuPDF["PyMuPDF Digital Text Layer"]
        EasyOCR["EasyOCR CPU Fallback Engine"]
        Extractor["Medication Candidate Extractor"]
        Normalizer["Drug Normalizer (3,346 Entities)"]
        Aggregator["Prescription Aggregator & Conflict Engine"]
        SafetyGate{"Safety Gate:\nphase4_eligible == True?"}
    end

    subgraph Safety ["Phase 4 Clinical Safety Engine (v4.0.0-baseline)"]
        DailyMed["DailyMed FDA Evidence Census (17,042 Pairs)"]
        MLClassifier["HistGradientBoosting (23 Features)"]
        Uncertainty["Deterministic Uncertainty Engine"]
        DuplicateDetector["Same-Class & Duplicate Therapy Engine"]
        DecisionEngine["Deterministic Safety Decision Engine"]
    end

    subgraph Persistence ["Relational State & Audit (PostgreSQL 16+)"]
        UsersTbl[("users (RBAC Identities)")]
        AnalysesTbl[("analyses (Executions & Metrics)")]
        MedsTbl[("medications (Canonical Entities)")]
        FindingsTbl[("findings (Immutable AI Decisions)")]
        ReviewTbl[("review_items & review_actions")]
        FilesTbl[("analysis_files (Metadata & Hashes)")]
        AuditTbl[("audit_events (Append-Only Log)")]
    end

    %% Connections
    UI -->|HTTPS / Bearer JWT| Router
    Router --> AuthModule
    Router --> FileService
    Router --> Lifespan

    Router -->|Input Regimen / File| Ingestion
    Ingestion --> PyMuPDF
    PyMuPDF -->|Scanned Page| EasyOCR
    PyMuPDF -->|Digital Page| Extractor
    EasyOCR --> Extractor
    Extractor --> Normalizer
    Normalizer --> Aggregator
    Aggregator --> SafetyGate

    SafetyGate -->|NO: REVIEW_REQUIRED| ReviewTbl
    SafetyGate -->|YES: Canonical Drugs| Safety

    Safety --> DailyMed
    Safety --> MLClassifier
    Safety --> Uncertainty
    Safety --> DuplicateDetector
    DailyMed & MLClassifier & Uncertainty & DuplicateDetector --> DecisionEngine

    DecisionEngine -->|Deterministic Findings| FindingsTbl
    Router -->|Transactional Commit| Persistence
    Router -->|Dual Write JSONL| AuditTbl
```

---

## 1. Architectural Layers

### 1.1 Client Layer (`frontend/`)
- Single-page application built on **React 18**, **TypeScript**, **Vite 5**, and **Tailwind CSS**.
- **Role**: Pure presentation and input capture.
- **Strict Constraint**: Contains zero clinical severity calculations, zero machine learning models, and zero autonomous prescribing functionality.

### 1.2 API Orchestration Layer (`src/api/`)
- Built on **FastAPI** with **Uvicorn ASGI**.
- Enforces request validation via Pydantic schemas, cryptographic JWT verification, 3-tier Role-Based Access Control (`ADMIN`, `CLINICIAN`, `REVIEWER`), and controlled prescription file boundaries.
- Pre-warms clinical decision engines at startup via lifespan handlers to achieve sub-millisecond route latency.

### 1.3 Document Ingestion Pipeline (`src/ocr/` - Phase 5.6)
- **Digital Text Routing**: PyMuPDF parses digital PDF text layers directly in < 5ms.
- **OCR Fallback**: EasyOCR CPU engine renders scanned raster images and extracts textual segments without requiring GPU acceleration.
- **Normalization**: Standardizes drug candidate strings against a curated master ontology containing **3,346 pharmaceutical entities**.
- **Prescription Aggregator**: Merges repeated drug mentions, computes frequency and strength conflicts, and serves as the sole gatekeeper for downstream clinical analysis.
- **Safety Handoff Gate**: Only inputs satisfying `processing_complete == True` and `phase4_eligible == True` may pass canonical drug names to Phase 4.

### 1.4 Clinical Safety Engine (`src/safety/` - Phase 4)
- **Baseline Version**: `4.0.0-baseline` (Permanently Immutable).
- **Authoritative Census**: 17,042 DailyMed FDA-validated interaction pairs.
- **ML Classifier**: Gradient-boosted tabular model (`HistGradientBoostingClassifier`) utilizing an audited 23-feature vector schema.
- **Output Tiers**: `CRITICAL`, `ADVISORY`, `REVIEW`, `NO_DOCUMENTED_INTERACTION`.

### 1.5 Persistence & Compliance Layer (`src/db/` - Phase 8)
- Managed **PostgreSQL 16+** with **SQLAlchemy 2.0** ORM and **Alembic** migrations.
- Stores execution metadata, normalized medications, immutable findings, and an append-only audit trail.
- Supports additive human-in-the-loop review actions (`review_actions`) that preserve the original AI decision intact.
