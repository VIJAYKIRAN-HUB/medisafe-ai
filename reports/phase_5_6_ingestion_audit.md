# Phase 5.6 — End-to-End Document Ingestion Pipeline Audit

**Document:** `reports/phase_5_6_ingestion_audit.md`  
**Phase:** 5.6 — End-to-End Document Ingestion Pipeline  
**System:** MediSafe AI Clinical Safety Copilot  
**Integrated Modules:** `src/ocr/schemas.py`, `src/ocr/engine.py`, `src/ocr/medication_extractor.py`, `src/ocr/normalizer.py`, `src/ocr/aggregator.py`  
**Downstream Engine:** `src/safety/safety_engine.py` (Phase 4 `SafetyEngine`)  

---

## 1. Architectural Overview & Component Reuse

Phase 5.6 unifies the validated modular components of Phase 5 into an end-to-end ingestion orchestrator (`src/ocr/ingestion.py`). 

Per requirements:
1. **Zero Redundancy:** Phase 5.6 does **not** duplicate or rewrite any upstream logic. It strictly connects the audited public interfaces of `OCREngine`, `MedicationExtractor`, `CandidateNormalizer`, and `PrescriptionAggregator`.
2. **Zero Clinical Alterations:** Phase 5.6 makes no interaction evaluations, clinical risk scoring, or dosage alterations.
3. **Hard Safety Gate:** Only inputs that achieve `READY_FOR_SAFETY_ANALYSIS` (where all pages succeed, all candidates resolve, and zero conflicts exist) can pass canonical drug names into Phase 4 `SafetyEngine`.

```
                    ┌────────────────────────────┐
                    │     PrescriptionInput      │
                    │   (Manual / Image / PDF)   │
                    └─────────────┬──────────────┘
                                  │
          ┌───────────────────────┼────────────────────────┐
          ▼                       ▼                        ▼
    [Manual List]            [Image File]             [PDF Document]
  Direct Conversion         OCREngine.extract     PyMuPDF Text Inspection
   to OCRSegments            (CPU EasyOCR)         ├── Digital Text Layer?
          │                       │                │    → Direct Text Extraction
          │                       │                └── Scanned / Image?
          │                       │                     → Render to Image → OCR
          └───────────────────────┼────────────────────────┘
                                  │
                                  ▼
                         List[OCRSegment]
                                  │
                                  ▼
                        MedicationExtractor
                                  │
                                  ▼
                     List[MedicationCandidate]
                      (Unnormalized / Raw)
                                  │
                                  ▼
                         CandidateNormalizer
                                  │
                                  ▼
                     List[MedicationCandidate]
                      (Normalized / Enriched)
                                  │
                                  ▼
                        PrescriptionAggregator
                                  │
                                  ▼
                     PrescriptionMedicationList
                                  │
               ┌──────────────────┴──────────────────┐
               ▼                                     ▼
   [READY_FOR_SAFETY_ANALYSIS]             [PARTIAL_REVIEW / EMPTY]
     phase4_eligible = True                 phase4_eligible = False
     to_phase4_input()                      to_phase4_input()
       → Canonical List                       → ValueError / Blocked
               │                                     │
               ▼                                     ▼
      Phase 4 SafetyEngine                     Human Review Item
```

---

## 2. Public Interfaces & Contract Specifications

### 2.1 Input Layer (`src/ocr/schemas.py`)
- **Contract:** `PrescriptionInput`
  - `input_type`: `InputType.MANUAL_LIST`, `InputType.IMAGE`, `InputType.PDF`
  - `manual_medications`: `Optional[List[str]]` (for manual list)
  - `file_path`: `Optional[str]` (for image / PDF files)
  - `filename`: `Optional[str]`
  - `source_metadata`: Non-PII dictionary

### 2.2 OCR & Text Layer (`src/ocr/engine.py` & PyMuPDF)
- **Image OCR:** `OCREngine.extract_image(image_path, page_number=1) -> List[OCRSegment]`
  - Output: `OCRSegment(text, ocr_confidence, page_number, bbox, source_info="EasyOCR_cpu")`
- **PDF Text Inspection & Routing:**
  - Per page: `page.get_text("text")`
  - If alphanumeric character count $\ge 10$: Digital Text path $\rightarrow$ direct line segmentation (`source_info="PyMuPDF_digital_text"`, `ocr_confidence=None`).
  - If $< 10$: Scanned PDF path $\rightarrow$ PyMuPDF page rendering (`page.get_pixmap(dpi=200)`) $\rightarrow$ temporary image $\rightarrow$ `OCREngine.extract_image()` (`source_info="EasyOCR_cpu"`).
  - Evaluates each page independently.

### 2.3 Medication Extraction Layer (`src/ocr/medication_extractor.py`)
- **Interface:** `MedicationExtractor.extract_candidates(segments: List[OCRSegment]) -> List[MedicationCandidate]`
- **Preserved Properties:** `raw_text`, `candidate_drug`, `strength`, `frequency`, `source_page`, `source_bbox`, `ocr_confidence`.
- **Constraint:** Zero normalization, zero typo substitution.

### 2.4 Drug Normalization Layer (`src/ocr/normalizer.py`)
- **Interface:** `CandidateNormalizer.resolve_candidates(candidates: List[MedicationCandidate]) -> List[MedicationCandidate]`
- **Staged Execution:** Exact canonical $\rightarrow$ Authoritative alias $\rightarrow$ Text cleaning $\rightarrow$ Controlled fuzzy matching ($\ge 0.85$ threshold, $\ge 0.10$ margin).
- **Enriched Metadata:** `canonical_name`, `display_name`, `pubchem_cid`, `atc_codes`, `resolution_confidence`, `resolution_status`.

### 2.5 Prescription Aggregation Layer (`src/ocr/aggregator.py`)
- **Interface:** `PrescriptionAggregator.aggregate_candidates(candidates: List[MedicationCandidate], prescription_id: Optional[str]) -> PrescriptionMedicationList`
- **Outputs:**
  - `resolved_medications`: Deduplicated by canonical drug, tracking occurrences and conflict audits.
  - `unresolved_medications`: Non-matching candidates requiring clinician review.
  - `ambiguous_medications`: Candidates within ambiguity margin requiring review.
  - `invalid_medications`: Blocklisted non-drug chemical compounds.
  - `generated_pairs`: Unique canonical pairs ($A < B$) with two-sided spatial provenance.
  - `overall_status`: `EMPTY`, `PARTIAL_REVIEW`, or `READY_FOR_SAFETY_ANALYSIS`.
  - `phase4_eligible`: `True` strictly if status is `READY_FOR_SAFETY_ANALYSIS`.

### 2.6 Phase 4 Handoff Contract (`src/safety/safety_engine.py`)
- **Handoff Gateway:** `PrescriptionMedicationList.to_phase4_input() -> List[str]`
- **Behavior:**
  - When `phase4_eligible == True`: Returns `[m.canonical_name for m in resolved_medications]`.
  - When `phase4_eligible == False`: Raises `ValueError` detailing review reasons. Raw OCR strings can **never** bypass normalization and enter Phase 4.

---

## 3. Error Propagation & Safety Failure Modes

| Failure Mode | Ingestion Handling | Resulting Status | Phase 4 Handoff |
| :--- | :--- | :--- | :--- |
| Missing file | Caught safely, structured error logged | `EMPTY` | Blocked (`ValueError`) |
| Unsupported extension | Caught safely, validation error logged | `EMPTY` | Blocked (`ValueError`) |
| Corrupted image/PDF | Caught safely, unreadable error logged | `EMPTY` | Blocked (`ValueError`) |
| Blank image / Empty PDF | Extracted count = 0 | `EMPTY` | Blocked (`ValueError`) |
| Partial page failure (e.g. Page 2 fails) | Page 1 retained, Page 2 error logged, `processing_complete=False` | `PARTIAL_REVIEW` | Blocked (`ValueError`) |
| Conflicting strength/frequency | Both preserved, conflict audit flagged | `PARTIAL_REVIEW` | Blocked (`ValueError`) |
| Ambiguous drug candidate | Partitioned to `ambiguous_medications` | `PARTIAL_REVIEW` | Blocked (`ValueError`) |
| Unresolved drug candidate | Partitioned to `unresolved_medications` | `PARTIAL_REVIEW` | Blocked (`ValueError`) |
