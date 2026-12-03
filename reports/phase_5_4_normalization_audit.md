# Phase 5.4 — Authoritative Drug Ontology & Normalization Audit

**Document:** `reports/phase_5_4_normalization_audit.md`  
**Phase:** 5.4 — Drug Name Normalization & Resolution  
**System:** MediSafe AI Clinical Safety Copilot  
**Authoritative Catalog:** `data/processed/drug_master.csv`  
**Phase 4 Normalization Reference:** `src/safety/normalizer.py`  

---

## 1. Executive Summary

Phase 5.4 establishes the safety-critical boundary between raw OCR medication candidates (`MedicationCandidate`) and the downstream clinical safety engine (`SafetyEngine` from Phase 4). 

Per safety regulations:
1. **Zero Second Ontology:** Phase 5.4 does **not** create a second, independent drug ontology. It strictly reuses `data/processed/drug_master.csv` and the foundational normalization contracts defined in Phase 4 (`src/safety/normalizer.py`).
2. **Conservative Resolution:** Ambiguous, unmapped, or low-confidence extractions must **never** be silently guessed or forced into a canonical identity. Such items are assigned `resolution_status = AMBIGUOUS` or `UNRESOLVED` with `requires_review = True`.
3. **Hard Phase 4 Gate:** Only medications with `resolution_status = RESOLVED` are eligible for automatic downstream safety analysis. Any unverified candidate halts automatic whole-regimen clearance.

---

## 2. Authoritative Dataset Audit (`data/processed/drug_master.csv`)

The project's authoritative drug master contains **3,346 unique registered pharmaceutical compounds and combinations**.

### 2.1 File Schema & Field Semantics

| Field Name | Type | Description | Nullable / Missing | Usage in Phase 5.4 |
| :--- | :--- | :--- | :--- | :--- |
| `drug_canonical` | `string` | Lowercase standardized canonical drug name | No (Primary Key) | Stage 1 canonical matching key |
| `drug_display_name`| `string` | Clinician-friendly display name / brand alias | No | Stage 2 deterministic alias matching |
| `pubchem_cid` | `integer / string`| Unique PubChem Compound ID | Yes (partially mapped) | Metadata enrichment |
| `atc_code` | `string` | WHO Anatomical Therapeutic Chemical code(s) (semicolon-delimited) | Yes (partially mapped) | Metadata enrichment & class verification |
| `entity_type` | `string` | Categorization: `drug` or `ion` | No | Entity filtering (reject non-drug ions) |
| `mapping_status` | `string` | `mapped`, `partially_mapped`, `unmapped` | No | Provenance & coverage tracking |

### 2.2 Field Distributions & Ontology Statistics

- **Total Entries:** 3,346
- **Entity Types:**
  - `drug`: 3,303 entries (98.7%)
  - `ion`: 43 entries (1.3%) — non-drug chemical ions (e.g. `acetate`, `calcium`, `magnesium cation`)
- **Mapping Coverage:**
  - `mapped`: Entries with both PubChem CID and WHO ATC code(s)
  - `partially_mapped`: Entries with either CID or ATC code (e.g., `adalimumab` has ATC `L04AB04` without CID)
  - `unmapped`: Entries validated by name but lacking external identifiers
- **Formulation & Salt Representation:**
  - Specific pharmaceutical salts and formulations (e.g., `warfarin sodium`, `abacavir sulfate`, `duloxetine delayed-release`) are cataloged as distinct canonical records with their specific CIDs and ATCs.
  - The ontology does **not** automatically collapse salts into parent compounds. Phase 5.4 must adhere to this: if the exact salt is present, map to that specific entity; do not invent pharmacological equivalence.

---

## 3. Phase 4 Normalization Architecture Audit (`src/safety/normalizer.py`)

Phase 4 defines foundational normalization primitives that Phase 5.4 incorporates and extends:

### 3.1 Text Normalization Functions
- `normalize_text(text: Optional[str]) -> str`:
  - Applies Unicode NFKC normalization (`unicodedata.normalize("NFKC", str(text))`).
  - Strips leading and trailing whitespace.
  - Collapses multiple whitespace characters (`re.sub(r"\s+", " ", text)`).
- `canonicalize_drug(raw: str) -> str`:
  - Standardizes text to lowercase: `normalize_text(raw).lower()`.
- `parse_atc_codes(atc_str: Optional[str]) -> List[str]`:
  - Splits semicolon-delimited ATC strings into clean uppercase lists.
- `is_pharma_drug(canon: str) -> bool`:
  - Enforces non-drug blocklist (`NON_DRUG_TERMS`: ethanol, caffeine, water, oxygen, ions, dietary minerals).

### 3.2 Ingestion & Lookup Logic in `DrugNormalizer`
- `_canonical_catalog`: Keyed by `canon` (`drug_canonical`), storing full metadata dictionaries.
- `_display_name_lookup`: Keyed by `disp.lower()` (`drug_display_name.lower()`), mapping brand/display names back to `canon`.

---

## 4. Phase 5.4 Architecture & Multi-Stage Resolution Strategy

`src/ocr/normalizer.py` will implement `CandidateNormalizer` reusing the existing master catalog without creating a secondary ontology.

### Resolution Pipeline Stages

```
   Raw Candidate Name (MedicationCandidate.candidate_drug)
                             ↓
   Stage 0: Pre-checks (Null check, empty string check, non-drug blocklist)
                             ↓
   Stage 1: Exact Canonical Match (candidate.lower() in _canonical_catalog)
            → Status: RESOLVED, Confidence: 1.0
                             ↓ (if no match)
   Stage 2: Deterministic Authoritative Alias Match (candidate.lower() in _display_name_lookup)
            → Status: RESOLVED, Confidence: 0.98
                             ↓ (if no match)
   Stage 3: Safe Textual Normalization (Unicode NFKC, punct stripping, spacing collapse)
            → Re-check Stage 1 & Stage 2
                             ↓ (if no match)
   Stage 4: Controlled Fuzzy Matching (Difflib / Levenshtein against authoritative names)
            ├── If best_score >= 0.85 AND (best_score - second_best_score) >= 0.10
            │     → Status: RESOLVED, Confidence: best_score
            ├── If best_score >= 0.85 BUT (best_score - second_best_score) < 0.10
            │     → Status: AMBIGUOUS, requires_review: True, possible_matches attached
            └── If best_score < 0.85
                  → Status: UNRESOLVED, requires_review: True, Confidence: 0.0
```

### Safety Margin and Confidence Rules
1. **Confidence Separation:**
   - `ocr_confidence`: Confidence from OCR visual token recognition (e.g., 0.95).
   - `resolution_confidence`: Algorithmic similarity / match confidence against ontology (e.g., 0.875).
   - The two scores are kept strictly distinct. They must never be merged or blended into a single artificial score.
2. **Provenance Preservation:**
   - The original `raw_text`, `candidate_drug`, spatial bounding box (`source_bbox`), and page number (`source_page`) remain unaltered.
3. **Handoff Contract with Phase 4:**
   - Only `MedicationCandidate` items with `resolution_status == ResolutionStatus.RESOLVED` are passed to `SafetyEngine.analyze_medications()`.
   - If any candidate is `AMBIGUOUS` or `UNRESOLVED`, `ExtractionResult.is_safe_for_engine` evaluates to `False`.
