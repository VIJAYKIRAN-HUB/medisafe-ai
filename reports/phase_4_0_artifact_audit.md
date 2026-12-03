# MediSafe AI — Phase 4.0: Existing Data & ML Artifact Forensic Audit

**Generated:** 2026-10-04  
**Project:** MediSafe AI — AI-Powered Medication Error & Drug Interaction Safety Copilot  
**Objective:** Audit and document all pre-existing Phase 1–3 data structures, ontology mappings, model artifacts, and feature pipelines to ensure 100% exact reproducibility during inference in the Phase 4 Medication Safety Decision Engine.

---

## 1. Executive Summary

Phase 3 produced a validated, leakage-free champion model:
- **Architecture:** `HistGradientBoostingClassifier(random_state=42)`
- **Benchmark Universe:** `full_1to2` (51,126 candidate pairs)
- **Operating Threshold:** `0.20`
- **Validation Status:** PASS (85,347 passed assertions, 0 critical errors)
- **Model Path:** `models/phase3/full_1to2/gradient_boosting/model.joblib`

This audit verifies that all required data contracts, metadata catalogs, feature definitions, and canonicalization procedures exist on disk and can be executed deterministically in production inference without drift or silent approximation.

---

## 2. Inventory of Required Artifacts

| Component | Filesystem Path | Artifact Verification Status | Format & Key Properties |
| :--- | :--- | :---: | :--- |
| **1. Champion Model Artifact** | `models/phase3/full_1to2/gradient_boosting/model.joblib` | **VERIFIED** (374,968 bytes) | Serialized `HistGradientBoostingClassifier`, 100 boosted trees, `random_state=42`. |
| **2. Preprocessor Artifact** | `models/phase3/full_1to2/gradient_boosting/preprocessor.joblib` | **VERIFIED** (4 bytes) | `None`. HistGradientBoosting requires no feature scaling; internal histogram binning is used. |
| **3. Predictor Feature Catalog** | `models/phase3/full_1to2/gradient_boosting/features.json` | **VERIFIED** (615 bytes) | 23 exact feature names in fixed deterministic column order (`count=23, is_scaled=false`). |
| **4. Drug Master Ontology** | `data/processed/drug_master.csv` | **VERIFIED** (187,902 bytes) | 3,347 unique canonical pharmaceutical drugs with display names, CIDs, ATCs, and mapping status. |
| **5. Authoritative Positive DDI Census** | `data/processed/ddi_pair_outcomes.csv` | **VERIFIED** (1,626,423 bytes) | 17,042 unique canonical interacting drug pairs with collapsed clinical outcomes. |
| **6. DailyMed Clinical Outcomes** | `data/processed/ddi_pair_outcomes.csv` | **VERIFIED** | Column `interaction_outcomes` containing specific FDA-documented interaction phrases. |
| **7. PubChem CID Mappings** | `data/processed/drug_master.csv` | **VERIFIED** | Column `pubchem_cid` (e.g. `(r)-warfarin` -> `54684598`). |
| **8. WHO ATC Mappings** | `data/processed/drug_master.csv` | **VERIFIED** | Column `atc_code` (semicolon-separated for multi-code compounds, e.g. `J05AF06;J05AF05`). |
| **9. Canonicalization Functions** | `src/data/build_full_datasets.py` | **VERIFIED** | `normalize_text`, `canonicalize_drug`, `make_canonical_pair`, `parse_atc`, `compute_jaccard`, `compute_max_prefix`. |
| **10. Validation Functions** | `src/models/validate_phase3.py` | **VERIFIED** | Assertion suite for model outputs, calibration, and zero-leakage evaluation. |

---

## 3. Predictor Feature Specification (Exact 23 Model Features)

The Phase 3 HistGradientBoosting champion model strictly expects the following 23 numerical features in exact sequential index order:

```json
[
  "has_cid_a",
  "has_cid_b",
  "both_have_cid",
  "num_atc_a",
  "num_atc_b",
  "atc_missing_flag",
  "same_atc_l1",
  "same_atc_l2",
  "same_atc_l3",
  "same_atc_l4",
  "atc_l1_jaccard",
  "atc_l2_jaccard",
  "atc_l3_jaccard",
  "atc_l4_jaccard",
  "max_atc_prefix_depth",
  "is_c_cardiovascular",
  "is_n_nervous",
  "is_b_blood",
  "is_j_antiinfective",
  "train_degree_drug_a",
  "train_degree_drug_b",
  "train_degree_sum",
  "train_degree_diff"
]
```

---

## 4. End-to-End Pair-to-Feature Mathematical Conversion

Given any raw pair of drug names `(drug_1, drug_2)`:

### Step 1: Deterministic Canonicalization
```python
da, db, pid = make_canonical_pair(drug_1, drug_2)
# Ensures:
# 1. Whitespace stripped and NFKC normalized.
# 2. Lowercased: canonicalize_drug(d) = normalize_text(d).lower().
# 3. Canonical alphabetical ordering: da < db.
# 4. Strict rejection of empty strings or self-pairs (da == db).
# 5. Stable pair identifier: pid = f"{da}||{db}".
```

### Step 2: Metadata & Ontology Resolution
From `data/processed/drug_master.csv`:
- `meta_a = drug_master.get(da, {})`
- `meta_b = drug_master.get(db, {})`
- `cid_a = meta_a.get("pubchem_cid", "")`
- `cid_b = meta_b.get("pubchem_cid", "")`
- `atc_a = meta_a.get("atc_code", "")`
- `atc_b = meta_b.get("atc_code", "")`

**PubChem CID Features:**
- `has_cid_a = int(bool(cid_a))`
- `has_cid_b = int(bool(cid_b))`
- `both_have_cid = int(bool(cid_a and cid_b))`

### Step 3: WHO ATC Hierarchical Decomposition
Parse ATC strings into uppercase code lists:
- `codes_a = parse_atc(atc_a)`
- `codes_b = parse_atc(atc_b)`
- `num_atc_a = len(codes_a)`
- `num_atc_b = len(codes_b)`
- `atc_missing_flag = int(num_atc_a == 0 or num_atc_b == 0)`

Extract hierarchical levels (L1 = 1 char, L2 = 3 chars, L3 = 4 chars, L4 = 5 chars):
- `same_atc_l1 = int(bool(l1_a & l1_b))`
- `same_atc_l2 = int(bool(l2_a & l2_b))`
- `same_atc_l3 = int(bool(l3_a & l3_b))`
- `same_atc_l4 = int(bool(l4_a & l4_b))`

Compute Jaccard similarity across code sets:
- `atc_l1_jaccard = round(len(l1_a & l1_b) / len(l1_a | l1_b), 4)` (or 0.0 if empty)
- `atc_l2_jaccard = compute_jaccard(l2_a, l2_b)`
- `atc_l3_jaccard = compute_jaccard(l3_a, l3_b)`
- `atc_l4_jaccard = compute_jaccard(l4_a, l4_b)`

Calculate maximum shared character prefix depth:
- `max_atc_prefix_depth = compute_max_prefix(codes_a, codes_b)` (range 0 to 7)

High-Risk Anatomical Organ System Indicator Flags (in union $L1_A \cup L1_B$):
- `is_c_cardiovascular = int("C" in all_l1)`
- `is_n_nervous = int("N" in all_l1)`
- `is_b_blood = int("B" in all_l1)`
- `is_j_antiinfective = int("J" in all_l1)`

### Step 4: Training Graph Degree Topology
To prevent data leakage and maintain exact fidelity to Phase 3 training, drug degrees must be extracted from the training split of the 1:2 benchmark:
- `train_degrees[d]` = frequency of drug `d` in the training split of `ddi_ml_features_full_1to2.csv`.
- For any entity not present in the training graph (cold-start novel drug or unmapped brand), `train_degrees.get(d, 0) = 0`.
- `train_degree_drug_a = deg_a`
- `train_degree_drug_b = deg_b`
- `train_degree_sum = deg_a + deg_b`
- `train_degree_diff = abs(deg_a - deg_b)`

---

## 5. Decision Layer Architecture Plan (Phase 4 Modules)

The Phase 4 engine will be structured inside `src/safety/`:
1. `schemas.py`: Formal Pydantic/dataclass schemas for inputs, normalized entities, findings, explanations, and audit logs.
2. `normalizer.py`: Deterministic text trimming, casing normalization, canonical name resolution, duplicate filtering.
3. `evidence.py`: Authoritative lookup against 17,042 DailyMed interaction pairs; outcome extraction.
4. `ml_predictor.py`: Champion model loader, feature extractor, probability generator with strict schema validation.
5. `duplicate_checker.py`: Exact duplicate detection, generic/brand duplication, same-class ATC overlap analysis.
6. `uncertainty.py`: Deterministic confidence classification (HIGH, MODERATE, LOW/REVIEW) based on degree, prefix depth, and cold-start status.
7. `risk_engine.py`: Multi-criteria risk scoring without arbitrary black boxes.
8. `decision_engine.py`: Deterministic policy precedence (Known Evidence -> Strong ML -> Moderate ML -> Review/Unresolved -> No Documented Interaction).
9. `explanation.py`: Evidence-backed clinical explanation generator (no unsupported claims, no autonomous prescribing).
10. `audit.py`: Full audit logger with JSON/PostgreSQL-compatible schema.
11. `safety_engine.py`: Unified API entry point: `SafetyEngine.analyze_medications(medications=[...])`.

---

## 6. Audit Verdict

**FEATURE GENERATION FOR INFERENCE CAN BE REPRODUCED EXACTLY.**  
All 10 required artifacts exist, are non-empty, and their logic has been traced to exact source implementations. Phase 4 implementation is cleared to proceed.
