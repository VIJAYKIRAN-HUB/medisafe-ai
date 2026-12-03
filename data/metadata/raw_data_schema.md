# Raw Data Schema & Data Dictionary

**Project:** MediSafe AI — AI-Powered Medication Error & Drug Interaction Safety Copilot  
**Phase:** Phase 1: Data Cleaning, Canonicalization & ML Data Contract  
**Document:** `data/metadata/raw_data_schema.md`  
**Version:** 1.0.0 (Phase 1 Baseline)  
**Date:** October 4, 2026  

---

## 1. Overview & Provenance

This document establishes the formal data dictionary and semantic mapping for the raw datasets utilized in MediSafe AI.

| Property | Value |
|---|---|
| **Source Dataset Release** | 2026 FDA/DailyMed Drug–Drug Interaction Dataset |
| **Source Package ID** | Research Archive ID: 19685458 |
| **Source Repository** | National Center for Biotechnology Information (NCBI) / Figshare / DailyMed |
| **Source Date** | 2026 Extraction Baseline |
| **Source Extraction Pipeline** | Automated parsing of FDA Structured Product Labeling (SPL) XML inserts from DailyMed |
| **Upstream Tools Used** | `lxml.etree` (XML parsing), `spaCy` (`en_core_web_sm` sentence tokenizer), `DrugBank` (synonym matcher), `NCBI PubChem API` (CID lookup), `WHO ATC` (PUG-View classification) |

---

## 2. Dataset 1: `ddi_2026.csv` Data Dictionary

### File Metadata
- **Source Path:** `19685458/ddi_2026.csv` (Mirror: `data/raw/ddi_2026.csv`)
- **File Size:** 1,988,266 bytes
- **Total Lines:** 36,891 lines
- **Total Data Rows:** 36,889 rows (excluding header and trailing newline)
- **Delimiters:** Comma (`,`), CRLF row terminators (`\r\n`)

### Column Mapping: Raw to Conceptual Schema

| Raw Column Name | Conceptual Field Name | Target ML Schema Field | Data Type | Nullable | Example Raw Value | Semantic Definition |
|---|---|---|---|:---:|---|---|
| `drug 1` | `drug_a` | `drug_a_original`<br>`drug_a_canonical` | String / Object | **NO** | `"Tolinase"`, `"Meperidine Hydrochloride"`, `"Renese-R"` | The subject pharmaceutical product whose FDA package insert / SPL label contained the interaction warning. Often represents a brand name, commercial formulation, or combination product. |
| `drug 2` | `drug_b` | `drug_b_original`<br>`drug_b_canonical` | String / Object | **NO** | `"Miconazole"`, `"Ethanol"`, `"Lithium cation"`, `"Warfarin"` | The co-administered interacting substance mentioned in the warning sentence. Typically an active generic ingredient, chemical compound, dietary substance, or mineral ion. |
| `interaction` | `interaction_type` | `interaction_type_original`<br>`interaction_type_canonical` | String / Object | **NO** | `"hypoglycemia"`, `"  drug exposure"`, `"increase bleeding risk"` | The clinical effect, adverse physiological reaction, or pharmacokinetic (PK) consequence resulting from co-administration. |

### Semantic Field Specifications

#### `drug_a` (Raw: `drug 1`)
- **Domain:** Pharmaceutical trade names, brand names, generic formulations, and salt complexes.
- **Directional Semantics:** In the DailyMed extraction methodology, `drug 1` is the **indexing drug product**. The sentence was extracted from the FDA-approved label of `drug 1`.
- **Known Quality Nuances:**
  - Case variations (e.g. `ZITHROMAX` vs `Zithromax`).
  - Combination drug strings (e.g. `amlodipine and valsartan`, `Hydrocodone Bitartrate and Acetaminophen`).
  - Salt specifications (e.g. `Meperidine Hydrochloride` vs `Meperidine HCl`).

#### `drug_b` (Raw: `drug 2`)
- **Domain:** Generic active pharmaceutical ingredients (APIs), inorganic salts, electrolytes, and dietary substances.
- **Directional Semantics:** Represents the co-prescribed or interacting agent detected by DrugBank phrase matching within the interaction section of `drug 1`.
- **Known Quality Nuances:**
  - Non-prescription substances present: `Ethanol` (702 occurrences), `Caffeine`, `Calcium`, `Magnesium cation`, `Iron`, `Carbonate ion`.
  - Pseudo-self-interactions with `drug 1` (e.g. `Trovan` paired with `Trovafloxacin`, `DOXYCYCLINE HYCLATE` paired with `Doxycycline`).

#### `interaction_type` (Raw: `interaction`)
- **Domain:** 20 standardized clinical outcome categories, optionally prefixed with directional modifiers (`increase`, `decrease`, `risk`).
- **Clinical Taxonomy:**
  1. Pharmacokinetic (PK): `drug exposure` (43.52% of dataset)
  2. Cardiovascular: `hypotension`, `hypertension`, `bradycardia`, `tachycardia`, `arrhythmia risk`, `qt prolongation`
  3. Coagulation & Hematologic: `bleeding risk`, `gi bleeding`
  4. Neurological & Psychiatric: `cns depression`, `respiratory depression`, `serotonin syndrome`, `seizure risk`
  5. Metabolic & Endocrine: `hypoglycemia`, `hyperglycemia`
  6. Renal & Electrolytes: `nephrotoxicity`, `hyperkalemia`, `hypokalemia`
  7. Hepatic: `hepatotoxicity`
  8. Hypersensitivity: `anaphylaxis`
- **Known Quality Nuances:**
  - 2,493 rows contain leading whitespace (e.g., `"  drug exposure"`).
  - Absence of discrete severity levels (Contraindicated, Major, Moderate, Minor).

---

## 3. Dataset 2: `drugs_atc_cid.csv` Data Dictionary

### File Metadata
- **Source Path:** `19685458/drugs_atc_cid.csv` (Mirror: `data/raw/drugs_atc_cid.csv`)
- **File Size:** 70,266 bytes
- **Total Lines:** 2,034 lines
- **Total Data Rows:** 2,032 records
- **Delimiters:** Comma (`,`), CRLF row terminators (`\r\n`)

### Column Mapping: Raw to Conceptual Schema

| Raw Column Name | Conceptual Field Name | Target Schema Field | Data Type | Nullable | Example Raw Value | Semantic Definition |
|---|---|---|---|:---:|---|---|
| `drug_name` | `drug_name` | `drug_display_name`<br>`drug_canonical` | String / Object | **NO** | `"Warfarin"`, `"Abacavir"`, `"Adalimumab"` | Name of the pharmaceutical entity as extracted from DailyMed labeling. |
| `cid` | `pubchem_cid` | `pubchem_cid` | String / Int | **YES (7.4%)** | `"54678486"`, `"441300"`, `""` | NCBI PubChem Compound Identifier (CID) providing chemical structure grounding. |
| `atc_codes` | `atc_code` | `atc_code` | String / Object | **YES (13.4%)** | `"B01AA03"`, `"J05AF06;J05AF05"` | World Health Organization (WHO) Anatomical Therapeutic Chemical classification code(s). Composite codes separated by semicolons. |

### Semantic Field Specifications

#### `pubchem_cid`
- **Domain:** Positive integer representing a unique chemical compound in the NCBI PubChem database.
- **Missing Value Handling:** Missing for biologics, monoclonal antibodies (e.g. `Adalimumab`, `ACTEMRA`), large peptides, and unclassified mixtures.
- **ML Utility:** Allows retrieval of molecular SMILES strings, 2D/3D chemical graphs, and Morgan/ECFP molecular fingerprints via RDKit.

#### `atc_code`
- **Domain:** 7-character alphanumeric string following the 5-level WHO ATC hierarchy:
  - Level 1: Anatomical main group (1 letter, e.g., `B` = Blood and blood forming organs)
  - Level 2: Therapeutic subgroup (2 digits, e.g., `B01` = Antithrombotic agents)
  - Level 3: Pharmacological subgroup (1 letter, e.g., `B01A` = Antithrombotic agents)
  - Level 4: Chemical subgroup (1 letter, e.g., `B01AA` = Vitamin K antagonists)
  - Level 5: Chemical substance (2 digits, e.g., `B01AA03` = Warfarin)
- **ML Utility:** Provides hierarchical semantic distance and pharmacological class embeddings.

---

## 4. Derived Conceptual Schema for Phase 1

### Target ML Interaction Table: `ddi_master_clean.csv`

```text
Field Name                     Type      Null?   Description
--------------------------------------------------------------------------------------------------
pair_id                        String    NO      Deterministic canonical key: min(a,b) + "||" + max(a,b)
drug_a_original                String    NO      Preserved raw drug 1 string
drug_b_original                String    NO      Preserved raw drug 2 string
drug_a_canonical               String    NO      Normalized, lowercased, trimmed drug a
drug_b_canonical               String    NO      Normalized, lowercased, trimmed drug b
interaction_type_original      String    NO      Preserved raw interaction string
interaction_type_canonical     String    NO      Cleaned, trimmed, lowercased clinical label
drug_a_pubchem_cid             String    YES     PubChem CID for drug a
drug_b_pubchem_cid             String    YES     PubChem CID for drug b
drug_a_atc                     String    YES     WHO ATC code for drug a
drug_b_atc                     String    YES     WHO ATC code for drug b
entity_type_a                  String    NO      Classification: drug, food, mineral, ion, chemical
entity_type_b                  String    NO      Classification: drug, food, mineral, ion, chemical
mapping_status_a               String    NO      mapped, partially_mapped, unmapped
mapping_status_b               String    NO      mapped, partially_mapped, unmapped
known_interaction              Integer   NO      Constant 1 (Observed interaction in FDA corpus)
source_dataset                 String    NO      Provenance identifier: "DailyMed_2026_FDA"
```

### Target Drug Catalog: `drug_master.csv`

```text
Field Name                     Type      Null?   Description
--------------------------------------------------------------------------------------------------
drug_canonical                 String    NO      Primary unique key (lowercase, trimmed)
drug_display_name              String    NO      Standardized Title/Display name
pubchem_cid                    String    YES     Associated PubChem CID
atc_code                       String    YES     Associated WHO ATC code(s)
entity_type                    String    NO      drug, food, mineral, ion, chemical, unknown
mapping_status                 String    NO      mapped, partially_mapped, unmapped, ambiguous
```
