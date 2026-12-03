# MediSafe AI — Phase 5.0 Input Pipeline & OCR Backend Audit Report

**Date:** 2026-10-04  
**Project:** MediSafe AI — AI-Powered Medication Error & Drug Interaction Safety Copilot  
**Phase:** Phase 5 — Prescription / Medication Input & OCR Pipeline  
**Document:** `reports/phase_5_0_input_pipeline_audit.md`

---

## 1. Executive Summary

Phase 5 introduces the ingestion layer that bridges real-world prescription inputs (manual text, digital PDFs, scanned PDFs, prescription images) with the deterministic normalization and Phase 4 `SafetyEngine`.

Before creating any extraction interfaces, a comprehensive environment probe was executed (`src/ocr/probe_env.py`) to inspect existing dependencies, system binaries, hardware acceleration, and test infrastructure.

This audit provides a factual evaluation of candidate OCR and document extraction engines, identifies technical constraints on Windows CPU environments, and delivers a definitive backend selection decision prioritizing zero-overhead, modular design, and clinical reliability.

---

## 2. Environment Probe Findings

The inspection executed in the runtime environment returned the following verified configuration:

### 2.1 Available Python Libraries
| Library | Version | Status | Relevance to Phase 5 |
| :--- | :---: | :---: | :--- |
| **Pillow (`PIL`)** | `12.2.0` | **AVAILABLE** | Image ingestion, format conversion, basic transforms |
| **OpenCV (`cv2`)** | `5.0.0` | **AVAILABLE** | Computer vision preprocessing (grayscale, adaptive thresholding, denoising) |
| **NumPy** | `2.2.5` | **AVAILABLE** | Array manipulation, coordinate geometry, bounding box processing |
| **PyTorch (`torch`)** | `2.11.0+cpu` | **AVAILABLE** | Deep learning framework runtime (CPU build) |
| **scikit-learn** | `1.9.1` | **AVAILABLE** | Phase 3 ML infrastructure |
| **joblib** | `1.5.3` | **AVAILABLE** | Model artifact persistence |

### 2.2 Missing / Uninstalled Candidates
| Component | Status | Impact / Notes |
| :--- | :---: | :--- |
| **`pytesseract`** | **NOT FOUND** | Python wrapper missing |
| **Tesseract binary (`tesseract.exe`)** | **NOT FOUND** | Native OCR executable not installed on Windows host |
| **`paddleocr` / `paddlepaddle`** | **NOT FOUND** | Deep learning OCR framework missing |
| **`easyocr`** | **NOT FOUND** | PyTorch-based OCR library missing |
| **`pypdf` / `PyPDF2` / `pdfplumber`** | **NOT FOUND** | Dedicated PDF text parsers missing |
| **`fitz` (`PyMuPDF`)** | **NOT FOUND** | PDF text and rasterization engine missing |
| **`pdftoppm` / `pdfimages`** | **NOT FOUND** | Poppler Windows binaries missing (scanned PDF rasterization barrier) |
| **`xgboost`** | **NOT FOUND** | Not required (HistGradientBoosting is champion) |

### 2.3 Hardware & System Constraints
- **Operating System:** Windows (win32 / x64)
- **CUDA Availability:** `torch.cuda.is_available() == False`
- **GPU Devices:** `0` (Strictly CPU-only execution)
- **External Binaries:** No Poppler (`pdftoppm`), no Tesseract native binaries available in system PATH.

---

## 3. Existing Project Assets & Reuse Analysis

### 3.1 Normalization & Ontology Resolution (`src/safety/normalizer.py`)
- **Directly Reusable:** Yes.
- **Capabilities:**
  - `normalize_text()`: Unicode NFKC normalization and whitespace collapsing.
  - `canonicalize_drug()`: Standardized lowercase transformation.
  - `is_pharma_drug()`: Rejects non-drug chemical/dietary terms (e.g., sodium, grapefruit, water).
  - `DrugNormalizer`: Resolves against `data/processed/drug_master.csv` (3,347 entries), maps aliases via display names, and retrieves PubChem CID and WHO ATC codes.
- **Role in Phase 5:** Phase 5 medication parsing will feed extracted candidate drug tokens directly into `DrugNormalizer` without duplicating normalization logic.

### 3.2 Phase 4 Safety Engine Interface (`src/safety/safety_engine.py`)
- **Directly Reusable:** Yes.
- **API Surface:**
  - `SafetyEngine.analyze_medications(medications: List[str]) -> SafetyAnalysisResponse`
  - `SafetyEngine.analyze_pair(drug_a_raw: str, drug_b_raw: str) -> SafetyFinding`
- **Integration Boundary:** Only medications marked with resolution status `RESOLVED` will be forwarded to `SafetyEngine`. Unresolved or ambiguous candidates will be directed to human review objects.

### 3.3 Drug Master Catalog (`data/processed/drug_master.csv`)
- Contains 3,347 cleaned entries with `drug_canonical`, `drug_display_name`, `pubchem_cid`, `atc_code`, `entity_type`, and `mapping_status`.
- Forms the authoritative ground truth for Phase 5 candidate matching.

### 3.4 Test & Validation Infrastructure
- Standard library `unittest` framework established in Phase 4.
- Deterministic test harness pattern (`src/safety/test_safety.py` and `src/safety/validate_phase4.py`) provides the template for `src/ocr/validate_phase5.py`.

---

## 4. Technical Comparison of OCR & Document Ingestion Candidates

| Evaluation Criteria | Option 1: PaddleOCR | Option 2: Tesseract + pytesseract | Option 3: EasyOCR | Option 4: PyMuPDF (`fitz`) [PDF] | Option 5: `pypdf` + `pdf2image` [PDF] |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Installation Complexity** | **High**: Requires `paddlepaddle` + `paddleocr`. Complex C++ wheels on Windows. | **High**: Requires separate Windows `.exe` installer (`tesseract-ocr-w64`), PATH configuration. | **Low**: Pure `pip install easyocr`. Leverages pre-installed PyTorch. | **Low**: Self-contained Windows binary wheel (`pip install PyMuPDF`). | **High**: `pdf2image` requires external Poppler binaries (`pdftoppm.exe`). |
| **Dependency Overhead** | **Very High** (~1.2 GB+): Introduces a second DL runtime alongside PyTorch. | **Moderate** (~80 MB binary + wrapper), but external to Python. | **Low/Moderate** (~60 MB library + ~50 MB model weights). **PyTorch already installed.** | **Low** (~20 MB self-contained wheel). | **Moderate**: Python package + external Poppler distribution. |
| **CPU Performance** | Moderate on CPU; optimized primarily for GPU/ONNX. | Good on clean typed text; fast on CPU. | Good on CPU using lightweight ResNet/CTC recognition heads. | N/A (Fast C text & render engine). | N/A (Python interpreter overhead). |
| **GPU Requirement** | Recommended, slow on CPU without MKL. | None (pure CPU). | None (fully functional on CPU; handles inference without CUDA). | None (pure CPU). | None (pure CPU). |
| **OCR Quality (Typed Prescriptions)** | Very High. | Moderate; sensitive to DPI, rotation, and non-binarized artifacts. | High; robust against mild skew, varied fonts, and camera contrast. | N/A (Extracts digital text directly). | N/A (Extracts digital text directly). |
| **Confidence Output** | Built-in per word/box (0.0 to 1.0). | Available via `image_to_data`, but word confidence is erratic. | Native first-class tuple output: `(bbox, text, confidence)`. | N/A (Native PDF font metrics). | N/A. |
| **Bounding Box Support** | Native polygon coordinates. | Native pixel coordinates `(x, y, w, h)`. | Native 4-point polygon `[[x1,y1], [x2,y2], [x3,y3], [x4,y4]]`. | Native text rects `(x0, y0, x1, y1)`. | Limited. |
| **PDF Compatibility** | Requires external PDF-to-image conversion. | Requires external PDF-to-image conversion. | Requires external PDF-to-image conversion. | **Universal**: Text extraction AND high-res page rendering in one library. | Text extraction only; cannot render without Poppler. |
| **Windows Compatibility** | Known DLL issues on Windows without Visual C++ runtimes. | Requires installer and hardcoded executable paths. | **Excellent**: Standard PyPI wheel runs natively on Windows. | **Excellent**: Precompiled Windows wheels. | Poor on Windows due to manual Poppler installation. |
| **Maintenance Complexity** | High. Dual-framework conflicts (PyTorch + Paddle). | High. Dependent on host OS binary installation and environment PATH. | **Low**: Unified within existing PyTorch ecosystem. | **Low**: Zero external OS dependencies. | High. Multi-step host binary maintenance. |

---

## 5. Architectural Separation of Ingestion Responsibilities

To avoid monolithic fragility and satisfy clinical traceability, the pipeline decouples three distinct responsibilities:

```text
Prescription Input (Image, Scanned PDF, Digital PDF, Manual List)
   │
   ├── [A] Native Digital PDF Text Extractor
   │     └── Direct text layer extraction (bypasses OCR for lossless digital text)
   │
   ├── [B] Scanned PDF-to-Image Page Rasterizer
   │     └── Renders multi-page scanned PDF pages into high-DPI RGB images
   │
   └── [C] Modular OCR Engine
         └── Extracts text tokens, bounding boxes, and confidence scores from bitmap images
```

---

## 6. Backend Selection Decision

### 6.1 Selected Components

| Ingestion Role | Selected Technology | Version / Requirement | Justification |
| :--- | :--- | :--- | :--- |
| **A. OCR Engine** | **EasyOCR** | `easyocr>=1.7.0` | **Leverages existing PyTorch (`2.11.0+cpu`).** Generates native `(bbox, text, confidence)` tuples. Pure Python/pip installation on Windows without external host installers. Reliable CPU execution for typed prescription labels. |
| **B. PDF Text Extractor** | **PyMuPDF (`fitz`)** | `PyMuPDF>=1.23.0` | Blazing-fast native vector text extraction for digital PDFs with character-level spatial coordinates. Zero external binary requirements. |
| **C. Scanned-PDF Renderer** | **PyMuPDF (`fitz`)** | Built-in `page.get_pixmap()` | Renders scanned PDF pages directly to PIL images in-memory at configurable DPI (e.g., 300 DPI) without requiring Poppler or `pdftoppm.exe`. |
| **D. Image Preprocessor** | **OpenCV (`cv2`) + Pillow** | Already Available (`cv2 5.0.0`, `Pillow 12.2.0`) | Deterministic grayscale, adaptive thresholding, and noise filtering using pre-installed libraries. |

### 6.2 Rejected Alternatives & Concrete Rationale
1. **PaddleOCR (Rejected):**
   - *Reason:* Unnecessary duplication of deep learning frameworks. The workspace already has PyTorch installed. Installing PaddlePaddle introduces a ~1.2 GB footprint and frequent Windows DLL compatibility friction without providing clinical benefit over EasyOCR for typed prescription labels.
2. **Tesseract + `pytesseract` (Rejected):**
   - *Reason:* Host environment lacks `tesseract.exe`. Mandating that healthcare end-users or automated containers install native Windows binaries and configure system environment variables introduces significant deployment friction. Furthermore, Tesseract's confidence scores are erratic without bespoke image binarization.
3. **`pypdf` + `pdf2image` (Rejected):**
   - *Reason:* `pdf2image` relies on external Poppler binaries (`pdftoppm`), which are confirmed missing on the host. `PyMuPDF` fulfills both text parsing and scanned page rendering in a single, self-contained wheel without external system dependencies.

### 6.3 Expected Installation Requirements
When cleared to install, the following targeted lightweight packages provide the complete Phase 5 pipeline:
```text
pip install PyMuPDF easyocr
```
- No CUDA installation required.
- No Windows native `.exe` installers required.
- No system PATH modifications required.
- Total download footprint is minimized because PyTorch is already present.

### 6.4 Supported File Formats & Scope
- **Direct Image Formats:** PNG, JPG/JPEG, WEBP, BMP, TIFF.
- **PDF Formats:** Single-page digital text PDF, multi-page digital text PDF, single-page scanned image PDF, multi-page scanned image PDF.
- **Manual Formats:** Structured JSON string list, comma-separated medication lists.

### 6.5 Technical Limitations & Safety Guardrails
- **Handwritten Prescriptions:** Unsupported. Clinical safety requires rejecting cursive/handwritten prescriptions as `REVIEW` / `AMBIGUOUS`. The system will not attempt speculative guessing on doctor handwriting.
- **Low Confidence Thresholding:** Any OCR token with confidence $< 0.60$ or character distortion is flagged as `AMBIGUOUS` / `REVIEW`.
- **Zero Hallucination Guarantee:** The parser extracts only explicitly visible text tokens and strictly prohibits inferring unstated dosages, schedules, or clinical indications.

---

## 7. Phase 5.1 Input Contract

Phase 5.1 establishes the formal, type-safe data contracts in `src/ocr/schemas.py` that govern all document ingestion, OCR token representation, candidate medication parsing, and safety engine handoff boundaries.

### 7.1 Data Contracts Overview

```text
PrescriptionInput (Manual List, Image, PDF)
   │
   ├── OCRSegment & BoundingBox (Fine-grained spatial tokens + OCR confidence)
   │
   ├── MedicationCandidate (Raw text + Candidate drug + Dual confidence)
   │     ├── ocr_confidence: Extraction certainty [0.0, 1.0]
   │     └── resolution_confidence: Master catalog matching score [0.0, 1.0]
   │
   ├── ResolutionStatus
   │     ├── RESOLVED   ──> Safe for Phase 4 SafetyEngine
   │     ├── AMBIGUOUS  ──> Mandates HumanReviewItem (never guessed)
   │     ├── UNRESOLVED ──> Mandates HumanReviewItem (never guessed)
   │     └── INVALID    ──> Rejected
   │
   └── ExtractionResult (Aggregate response with is_safe_for_engine gate)
```

### 7.2 Schema Specification

| Schema Class | Key Fields | Clinical & System Purpose |
| :--- | :--- | :--- |
| **`PrescriptionInput`** | `input_type` (`MANUAL_LIST`, `IMAGE`, `PDF`), `input_id`, `filename`, `file_bytes_sha256`, `file_path`, `manual_medications`, `source_metadata`, `status` | Standardized intake wrapper. Rejects empty lists, missing paths, and prohibited patient PII keys (`patient_name`, `ssn`, `dob`). |
| **`BoundingBox`** | `x_min`, `y_min`, `x_max`, `y_max`, `polygon` (4-point EasyOCR polygon) | Spatial bounding coordinates. Validates coordinate geometry (`x_min <= x_max`, `y_min <= y_max`). |
| **`OCRSegment`** | `text`, `ocr_confidence` [0.0, 1.0], `page_number` (>= 1), `bbox`, `source_info`, `segment_id` | Granular textual token representation preserving extraction confidence and spatial origin. |
| **`MedicationCandidate`** | `raw_text`, `candidate_drug`, `strength`, `frequency`, `source_page`, `source_bbox`, `ocr_confidence`, `resolution_confidence`, `resolution_status`, `canonical_name`, `display_name`, `requires_review`, `possible_matches` | Extracted candidate medication entry with strict separation of OCR confidence from catalog resolution confidence. If not `RESOLVED`, `requires_review` is strictly enforced as `True`. |
| **`HumanReviewItem`** | `raw_text`, `candidate`, `resolution_status`, `possible_matches`, `ocr_confidence`, `resolution_confidence`, `reason`, `bbox` | Clinician review payload for ambiguous/unresolved items. Precludes silent model hallucination. |
| **`ExtractionResult`** | `extraction_id`, `input_metadata`, `overall_status`, `extracted_full_text`, `ocr_segments`, `medication_candidates`, `warnings`, `errors`, `source_type` | Aggregate ingestion response. Computes `resolved_candidates`, `unresolved_candidates`, `review_items`, and `is_safe_for_engine`. |

### 7.3 Clinical Safety Boundaries & Invariants

1. **Zero Autonomous Prescribing Language:**
   All schemas were audited to guarantee zero presence of fields suggesting clinical diagnosis, treatment recommendations, dosage alterations, or autonomous prescribing (`diagnosis`, `prescribe`, `dosage_recommendation`, `medication_change`, etc.).
2. **Dual-Confidence Separation:**
   OCR confidence (extraction quality) is strictly segregated from drug-resolution confidence (ontology match certainty). A high-confidence OCR reading of a typo (e.g., `Warfarln` at 0.98 OCR confidence) does not grant resolution confidence; it evaluates to `AMBIGUOUS` with a human review mandate.
3. **Engine Ingestion Gate (`is_safe_for_engine`):**
   Only candidate medications with `ResolutionStatus.RESOLVED` are eligible for Phase 4 `SafetyEngine` ingestion. If an extraction contains even a single unresolved or ambiguous medication, `is_safe_for_engine` evaluates to `False`, requiring clinician review before treating regimen analysis as complete.
4. **Security & Privacy Invariant:**
   `PrescriptionInput` actively scans `source_metadata` and strictly raises `ValueError` if patient-identifying keys (`patient_name`, `ssn`, `dob`, `phone_number`) are detected.

---

## 8. Status & Sign-off

- **Phase 5.0 Audit:** **COMPLETE & APPROVED**
- **Phase 5.1 Input Contract:** **IMPLEMENTED & VALIDATED**
- **Phase 4 Safety Invariants:** Preserved (Bit-for-bit identical decision outputs, 0 modifications)
- **Next Step:** Awaiting user review and authorization to proceed to Phase 5.2 (Modular OCR Engine Implementation).

