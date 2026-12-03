# Phase 5.5 — Prescription-Level Aggregation & Contract Audit

**Document:** `reports/phase_5_5_aggregation_audit.md`  
**Phase:** 5.5 — Prescription-Level Aggregation & Medication List Construction  
**System:** MediSafe AI Clinical Safety Copilot  
**Upstream Modules:** `src/ocr/schemas.py`, `src/ocr/medication_extractor.py`, `src/ocr/normalizer.py`  
**Downstream Consumer:** `src/safety/safety_engine.py` (Phase 4 `SafetyEngine`)  

---

## 1. Executive Summary

Phase 5.5 sits immediately between candidate normalization (Phase 5.4) and clinical safety analysis (Phase 4). Its responsibility is to aggregate normalized medication candidates into a coherent, deduplicated, provenance-preserving prescription-level medication list.

Critical constraints:
1. **Zero Clinical Alterations:** Phase 5.5 makes no interaction determinations, no clinical risk evaluations, and no dosage modifications.
2. **Contract Compatibility:** Phase 5.5 outputs a structured representation that directly maps to the Phase 4 `SafetyEngine.analyze_medications(medications: List[str])` contract while retaining fine-grained OCR spatial provenance.
3. **Hard Phase 4 Boundary:** If even a single candidate within a prescription is unresolved or ambiguous, or if conflicting strengths/frequencies exist for a canonical drug, the prescription status is `PARTIAL_REVIEW` and `phase4_eligible` is strictly `False`.

---

## 2. Upstream OCR & Extraction Contract Audit

| Module | Component | Data Contract Produced | Fields Relevant to Aggregation |
| :--- | :--- | :--- | :--- |
| `src/ocr/schemas.py` | `MedicationCandidate` | Candidate entity | `candidate_drug`, `canonical_name`, `strength`, `frequency`, `source_page`, `source_bbox`, `ocr_confidence`, `resolution_confidence`, `resolution_status` |
| `src/ocr/schemas.py` | `BoundingBox` | Spatial token bounds | `x_min`, `y_min`, `x_max`, `y_max`, `polygon` |
| `src/ocr/normalizer.py` | `CandidateNormalizer` | Enriched `MedicationCandidate` | `ResolutionStatus.RESOLVED`, `AMBIGUOUS`, `UNRESOLVED`, `INVALID`, `pubchem_cid`, `atc_codes` |

---

## 3. Downstream Phase 4 SafetyEngine Contract Audit

### 3.1 Input Contract (`SafetyEngine.analyze_medications`)
- **Signature:** `analyze_medications(medications: List[str], patient_context: Optional[Dict[str, Any]] = None) -> SafetyAnalysisResponse`
- **Expected Drug Strings:** Clean canonical drug strings (e.g., `"warfarin"`, `"amiodarone"`, `"aspirin"`).
- **Pair Ordering Contract:**
  - Drugs in pairs are ordered strictly alphabetically: `da.canonical_name < db.canonical_name`.
  - Canonical pair ID format: `f"{da.canonical_name}||{db.canonical_name}"`.
  - Self-pairs (`da.canonical_name == db.canonical_name`) are strictly rejected.
  - Reverse duplicates (`db||da`) are strictly excluded.
- **Duplicate Detection in Phase 4:**
  - `DuplicateChecker.check_duplicates()` identifies exact name duplicates and same-class therapeutic duplicates.
  - Phase 4 expects pairwise interaction analysis to run only on unique canonical drugs.

---

## 4. Phase 5.5 Aggregation & Provenance Architecture

To bridge OCR extraction with Phase 4 without creating competing schemas, Phase 5.5 defines:

### 4.1 Data Models
1. **`MedicationOccurrence`:** Captures an individual OCR detection of a medication, holding its raw text, candidate name, strength, frequency, source page, bounding box, and confidence scores.
2. **`ResolvedMedication`:** Aggregates multiple occurrences of the same canonical drug. Contains:
   - `canonical_name`: Standardized canonical identity.
   - `display_name`: Clinician-friendly display name.
   - `pubchem_cid`: PubChem CID if mapped.
   - `atc_codes`: WHO ATC codes list.
   - `occurrences`: List of all `MedicationOccurrence` instances.
   - `occurrence_count`: Count of times detected.
   - `strengths`: Unique non-null extracted strengths.
   - `frequencies`: Unique non-null extracted frequencies.
   - `has_strength_conflict`: True if $> 1$ distinct non-null strengths exist.
   - `has_frequency_conflict`: True if $> 1$ distinct non-null frequencies exist.
   - `requires_review`: True if any conflict exists.
3. **`MedicationPairItem`:** Captures unique canonical pairs with complete two-sided provenance back to source bounding boxes and pages.
4. **`PrescriptionSummary`:** High-level counts, status, and eligibility flags.
5. **`PrescriptionMedicationList`:** Complete prescription-level container with status, resolution completeness, Phase 4 eligibility, and clinical handoff methods (`to_phase4_input()`).

### 4.2 Status State Machine
- `EMPTY`: Zero candidates extracted, or candidate list is empty.
- `PARTIAL_REVIEW`: At least one candidate extracted, but one or more are `AMBIGUOUS`, `UNRESOLVED`, `INVALID`, or contain conflicting strengths/frequencies.
- `READY_FOR_SAFETY_ANALYSIS`: At least one candidate resolved, exactly zero unresolved/ambiguous/invalid candidates, and zero conflicts.
- **Safety Invariant:** `READY_FOR_SAFETY_ANALYSIS` indicates input completeness only. It is **never** termed `SAFE`.
