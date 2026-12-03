# Raw Data Directory — Provenance & Preservation

**Project:** MediSafe AI — AI-Powered Medication Error & Drug Interaction Safety Copilot  
**Phase:** Phase 1: Data Cleaning, Canonicalization & ML Data Contract  
**Policy:** **STRICTLY IMMUTABLE — DO NOT EDIT, MODIFY, OR OVERWRITE**

---

## 1. Raw Data Sources & Provenance

The raw datasets in this project originate from the 2026 FDA/DailyMed Drug–Drug Interaction research release (Repository ID: 19685458).

### Source File 1: `ddi_2026.csv`
- **Source Location:** `19685458/ddi_2026.csv`
- **Local Copy Target:** `data/raw/ddi_2026.csv`
- **File Size:** 1,988,266 bytes (~1.90 MiB)
- **Total Lines:** 36,891 lines (1 header line + 36,889 data records + 1 trailing empty newline)
- **Raw Schema:** `drug 1,drug 2,interaction`
- **Provenance:** Extracted directly from FDA Structured Product Labeling (SPL) XML inserts published on DailyMed. Sentence segmentation was conducted via spaCy, drug entity mentions matched against DrugBank synonym lexicons, and interaction outcomes categorized via clinical phrase matching.
- **Characteristics:** Positive-only documented interactions (zero negative/safe examples).

### Source File 2: `drugs_atc_cid.csv`
- **Source Location:** `19685458/drugs_atc_cid.csv`
- **Local Copy Target:** `data/raw/drugs_atc_cid.csv`
- **File Size:** 70,266 bytes (~70.3 KB)
- **Total Lines:** 2,034 lines (1 header line + 2,032 data records + 1 trailing empty newline)
- **Raw Schema:** `drug_name,cid,atc_codes`
- **Provenance:** Grounding dictionary mapping DailyMed drug names to NCBI PubChem Compound Identifiers (CIDs) and WHO Anatomical Therapeutic Chemical (ATC) classification codes.

### Source Archive: `19685458.zip`
- **Location:** `v:\MediSafe AI\19685458.zip`
- **Size:** 2,094,311 bytes
- **Contents:** Contains the original uncompressed ETL scripts (`extract_ddi.py`, `filter_ddi.py`, `clean_ddi.py`, `clean_drug_names.py`, `atc_cid.py`, `complete_atc_cid.py`) and the raw CSV extracts.

---

## 2. Immutability & Preservation Rules

1. **Original Source Protection:** Files located in `19685458/` must never be modified, deleted, moved, or overwritten.
2. **Raw Mirror:** Files copied into `data/raw/` serve as the clean mirror for the data pipeline and must remain read-only.
3. **Pipeline Ingestion:** All data cleaning, canonicalization, normalization, and enrichment operations must output exclusively to `data/processed/` and `data/metadata/`.
