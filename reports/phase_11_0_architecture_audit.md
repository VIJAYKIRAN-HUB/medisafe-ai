# MediSafe AI — Phase 11.0 Architecture Audit & Extension Blueprint
## Live Medication Knowledge & Evidence Integration

**Document:** `reports/phase_11_0_architecture_audit.md`  
**Phase:** Phase 11 — Live Medication Knowledge + Evidence Integration  
**Date:** October 2026  
**Status:** ARCHITECTURE AUDIT COMPLETE — EXTENSION BLUEPRINT APPROVED  
**Safety Invariant:** Zero modification to Phase 4 (`v4.0.0-baseline`) or Phase 5.6 (`v5.6.0`) core logic  

---

## 1. Executive Summary

MediSafe AI currently operates with a highly validated, closed-world medication safety model:
- **Ontology:** 3,346 canonical drug entities in `data/processed/drug_master.csv` with PubChem CIDs and WHO ATC codes.
- **Authoritative Interaction Census:** 17,042 positive pairwise drug-drug interaction records extracted from FDA DailyMed structured product labeling (`data/processed/ddi_pair_outcomes.csv`).
- **ML Signal:** HistGradientBoostingClassifier (23 graph/pharmacological features) providing probabilistic risk support.
- **Safety Engine:** Phase 4 two-tier alert engine (`v4.0.0-baseline`) enforcing strict conservatism, uncertainty classification, duplicate therapy detection, and human review gating.
- **Document Ingestion:** Phase 5.6 (`v5.6.0`) multi-stage OCR extraction (EasyOCR + PyMuPDF) and candidate normalization with mandatory `phase4_eligible` safety gating.

Phase 11 upgrades MediSafe AI into a **live evidence-assisted medication safety copilot** by integrating:
1. **NLM RxNorm REST API:** Real-time normalized clinical drug concepts, RxCUI identifiers, and active ingredient mapping.
2. **FDA openFDA Drug-Label API:** Up-to-date structured labeling (Boxed Warnings, Contraindications, Drug Interactions, Adverse Reactions).
3. **Local Authoritative DDI Evidence:** Retaining the 17,042-pair FDA DailyMed census as the immutable local ground truth.
4. **Existing ML Model:** Retaining model probabilities as a supporting risk signal (`MODEL_RISK_SIGNAL`), not clinical truth.
5. **PostgreSQL-Backed Evidence Cache:** Durable, privacy-preserving caching (`external_drug_identity_cache`, `external_evidence_cache`) with configurable TTLs and graceful stale-fallback semantics.

---

## 2. Existing System Architecture Audit

### 2.1 Existing Evidence Architecture (`src/safety/evidence.py`)
- **Corpus:** `data/processed/ddi_pair_outcomes.csv` containing 17,042 unique canonical pairs formatted as `drug_a_canonical < drug_b_canonical` with `pair_id` (`drug_a||drug_b`).
- **Status Classification:**
  - `KNOWN_DOCUMENTED_INTERACTION`: Pair exists in DailyMed census (includes exact clinical outcome phrases).
  - `INSUFFICIENT_EVIDENCE_UNRESOLVED`: Either drug is unmapped or unknown in master ontology.
  - `NO_DOCUMENTED_INTERACTION_FOUND`: Both drugs exist in ontology, but no interaction is documented in DailyMed.
- **Invariance:** Never converts `NO_DOCUMENTED_INTERACTION_FOUND` into "Safe".

### 2.2 Existing Drug Normalization Architecture (`src/safety/normalizer.py` & `src/ocr/normalizer.py`)
- **Catalog:** `DrugNormalizer` loads 3,346 drugs from `drug_master.csv`.
- **Normalization:** Unicode NFKC normalization, whitespace collapse, lowercase transformation.
- **Candidate Resolver (`CandidateNormalizer`):** 5-stage deterministic matching:
  - Stage 0: Pre-checks (empty strings, non-pharma blocklist).
  - Stage 1: Exact lowercase canonical match.
  - Stage 2: Authoritative alias match (brand/display names).
  - Stage 3: Punctuation/spacing cleanup.
  - Stage 4: Controlled fuzzy matching with strict threshold (0.85) and ambiguity margin (0.10).
- **Gating Invariant:** Any candidate resulting in `UNRESOLVED` or `AMBIGUOUS` is blocked from Phase 4 handoff (`phase4_eligible = False`).

### 2.3 Existing ML Architecture (`src/safety/ml_predictor.py`)
- **Classifier:** scikit-learn `HistGradientBoostingClassifier` trained on 23 topological and biochemical features.
- **Thresholds:**
  - High risk: `p >= 0.75`
  - Moderate risk: `0.40 <= p < 0.75`
  - Low risk: `p < 0.40`
- **Role:** Supporting signal only. Cold-start and unseen entities are flagged with high uncertainty and forced to clinician review.

### 2.4 Existing API Flow (`src/api/routes/analyze.py`)
```
Request (/analyze or /analyze/manual)
  ↓
Ingestion Pipeline (Phase 5.6)
  ↓
PrescriptionAggregator (Computes processing_complete & phase4_eligible)
  ↓
Handoff Gate:
  ├── If phase4_eligible == False:
  │     Return HTTP 200 (status: "REVIEW_REQUIRED", phase4_called: False)
  └── If phase4_eligible == True:
        Execute SafetyEngine.analyze_medications()
        Return HTTP 200 (status: "READY_FOR_SAFETY_ANALYSIS", phase4_called: True)
```

---

## 3. Proposed Live Evidence Architecture & Integration Points

### 3.1 Conceptual Execution Pipeline
```
INPUT (Manual or Document)
  ↓
Phase 5.6 extraction & Candidate Normalization (UNTOUCHED)
  ↓
Handoff Gate Evaluation (UNTOUCHED)
  ├── Blocked → Return REVIEW_REQUIRED (phase4_called = False)
  └── Eligible → Proceed
        ↓
Phase 4 SafetyEngine Execution (UNTOUCHED CLINICAL CORE)
  ↓
Live Evidence Enrichment Layer:
  ┌────────────────────────────────────────────────────────┐
  │ 1. RxNorm Client:                                      │
  │    - Check external_drug_identity_cache                │
  │    - Fetch RxCUI, normalized name, ingredients         │
  │ 2. openFDA Client:                                     │
  │    - Check external_evidence_cache                     │
  │    - Fetch Boxed Warnings, Contraindications, DDIs     │
  │ 3. Direct Pair Evidence Extraction:                    │
  │    - Direct mention of Drug B in Drug A's label        │
  │    - Distinguish from generic class/unrelated warnings │
  │ 4. Reconciler:                                         │
  │    - Synthesize Local DDI + RxNorm + openFDA + ML      │
  └────────────────────────────────────────────────────────┘
        ↓
Enriched API Response (Backward-compatible with existing schema)
        ↓
PostgreSQL Persistence (Analysis record + Cache updates)
```

### 3.2 Evidence Reconciliation Precedence
To prevent weak or noisy web data from compromising safety:
1. **Level 1 (Highest Precedence):** Documented interaction in authoritative local 17,042-pair DailyMed census.
2. **Level 2:** Direct authoritative labeling interaction documented in FDA openFDA label matching the specific co-administered medication.
3. **Level 3:** Strong general warning / boxed warning / contraindication in openFDA label for an individual medication.
4. **Level 4:** Existing HistGradientBoosting ML risk signal.
5. **Level 5:** Weak similarity or statistical association.

**Safety Rule:** Evidence is additive. External evidence can elevate a case to `REVIEW` or supply clinical context, but lack of external evidence can **never** downgrade a local documented interaction or claim clinical safety.

---

## 4. Architectural Boundaries

### 4.1 Files That Must Remain Strictly Untouched
| Component | Files | Reason |
| :--- | :--- | :--- |
| **Phase 4 Safety Engine** | `src/safety/safety_engine.py`<br>`src/safety/decision_engine.py`<br>`src/safety/evidence.py`<br>`src/safety/ml_predictor.py`<br>`src/safety/uncertainty.py`<br>`src/safety/duplicate_checker.py`<br>`src/safety/risk_engine.py`<br>`src/safety/explanation.py`<br>`src/safety/audit.py`<br>`src/safety/normalizer.py` | Core clinical decision logic, thresholds, and DailyMed interaction census are frozen at `v4.0.0-baseline`. |
| **Phase 5.6 Ingestion** | `src/ocr/ingestion.py`<br>`src/ocr/engine.py`<br>`src/ocr/normalizer.py`<br>`src/ocr/aggregator.py`<br>`src/ocr/medication_extractor.py`<br>`src/ocr/schemas.py` | Multi-page OCR extraction, candidate normalization, and `phase4_eligible` gate are frozen at `v5.6.0`. |
| **Authoritative Data** | `data/processed/ddi_pair_outcomes.csv`<br>`data/processed/drug_master.csv` | Immutable training and reference data. |

### 4.2 Files to be Extended / Created
| Category | File Path | Scope |
| :--- | :--- | :--- |
| **New Integrations** | `src/integrations/rxnorm/` | RxNorm REST API client, schemas, cache, and service. |
| **New Integrations** | `src/integrations/openfda/` | openFDA drug-label API client, schemas, cache, and service. |
| **New Live Evidence** | `src/safety/live_evidence/` | Collector, models, reconciler, and evidence orchestration service. |
| **Database Models** | `src/db/models.py` | Add `ExternalDrugIdentityCache` and `ExternalEvidenceCache` models. |
| **Database Migrations** | `src/db/migrations/versions/002_live_evidence_cache.py` | Alembic migration for cache tables. |
| **API Schemas** | `src/api/schemas.py` | Add optional, backward-compatible `live_evidence` fields to `AnalyzeResponse` and `PairFindingResponse`. |
| **API Router** | `src/api/routes/analyze.py` | Call live evidence enrichment service post-Phase 4 handoff. |
| **Frontend** | `frontend/src/types/api.ts`<br>`frontend/src/pages/Results.tsx` | Extend results view with collapsible Live Evidence cards (RxCUI, FDA label excerpts, provenance). |
| **Documentation** | `docs/LIVE_EVIDENCE.md` | Complete architectural documentation and operational runbook. |

---

## 5. Risk Analysis & Mitigations

| Risk | Severity | Mitigation Strategy |
| :--- | :---: | :--- |
| **External API Outage / Network Timeout** | High | Strict timeouts (3s default), bounded retries (max 2), non-blocking fallback to existing local Phase 4 path. Analysis never fails due to third-party outages. |
| **API Rate Limiting (HTTP 429)** | High | PostgreSQL persistent cache (7-day default TTL) to minimize redundant outbound HTTP calls; exponential backoff. |
| **False Negative / "Absence of Evidence = Safe" Fallback** | Critical | Explicit status distinction: `LIVE_EVIDENCE_NOT_FOUND` vs `LIVE_EVIDENCE_UNAVAILABLE`. Clear disclaimer: "Absence of documented interaction does not establish clinical safety." |
| **Noisy Individual Labels Interpreted as Pair Interactions** | Critical | Explicit text matching algorithm requiring Drug B's canonical or alias names to appear inside Drug A's interaction/warning sections before tagging as direct pair evidence. |
| **Performance Degradation** | Medium | Asynchronous/concurrent evidence collection for distinct medications; caching layer; sub-second timeouts. |
| **Data Privacy Leakage** | Critical | No patient context, age, gender, or health record data is sent to RxNorm or openFDA. Only isolated medication strings are queried. No auth tokens or credentials logged. |

---

## 6. Implementation Plan & Phases

1. **Step 1:** Architecture Audit (this document: `reports/phase_11_0_architecture_audit.md`).
2. **Step 2:** Database Cache Models (`src/db/models.py`) and Alembic migration (`002_live_evidence_cache.py`).
3. **Step 3 & 4:** NLM RxNorm Integration (`src/integrations/rxnorm/`).
4. **Step 5 & 6:** FDA openFDA Integration (`src/integrations/openfda/`).
5. **Step 7–10:** Live Evidence Engine & Reconciler (`src/safety/live_evidence/`).
6. **Step 11–16:** API Extension & Schemas (`src/api/schemas.py`, `src/api/routes/analyze.py`).
7. **Step 17:** Frontend UI Extension (`frontend/src/pages/Results.tsx`, `frontend/src/types/api.ts`).
8. **Step 18–22:** Comprehensive Mocked Test Suite (40 unit/integration tests) + Optional Live Network Smoke Test.
9. **Step 23–26:** Safety & Regression Verification (Phase 4, Phase 5.6, Phase 6/8/9).
10. **Step 27–30:** Master Documentation (`docs/LIVE_EVIDENCE.md`) and Master Validation Report (`reports/phase_11_live_evidence_validation.md`).

---
*MediSafe AI Clinical Architecture Directorate — Phase 11.0 Audit Complete*
