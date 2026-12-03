# MediSafe AI — Phase 3.0: Pre-Training Data & Feature Audit Report

**Generated:** 2026-10-04  
**Project:** MediSafe AI — AI-Powered Medication Error & Drug Interaction Safety Copilot  
**Authoritative Positive Population:** 17,042 unique canonical pairs  
**Scope:** Pre-training structural, statistical, and leakage audit of ML candidate feature matrices  

---

## 1. Executive Summary & Gate Decision

| Check Category | Benchmark 1:1 | Benchmark 1:2 | Gate Status |
| :--- | :---: | :---: | :---: |
| **Total Rows** | 34,084 | 51,126 | **PASS** |
| **Authoritative Positive Pairs Preserved** | 17,042 (100.0%) | 17,042 (100.0%) | **PASS** |
| **Negative Samples Ratio** | 17,042 (1:1.00) | 34,084 (1:2.00) | **PASS** |
| **Canonical Ordering Violations (`da >= db`)** | 0 | 0 | **PASS** |
| **Duplicate Pair IDs** | 0 | 0 | **PASS** |
| **Missing Values (All 23 Features)** | 0 (0.00%) | 0 (0.00%) | **PASS** |
| **Target Leakage (Prohibited Columns)** | 0 detected | 0 detected | **PASS** |
| **Split Leakage (Transductive Disjointness)** | 100.0% Disjoint | 100.0% Disjoint | **PASS** |
| **Graph Topology Leakage (Degree Isolation)** | Fitted strictly on `train` | Fitted strictly on `train` | **PASS** |
| **Overall Gate Decision** | **CLEARED FOR MODEL TRAINING** | **CLEARED FOR MODEL TRAINING** | **PASS** |

---

## 2. Dataset Split Sizes & Class Balance

### A. Full 1:1 Benchmark (`ddi_ml_features_full_1to1.csv`)
- **Total Pair Candidates:** 34,084
- **Positive Candidates (label = 1, `known_observed_interaction`):** 17,042 (50.00%)
- **Negative Candidates (label = 0, `sampled_unobserved`):** 17,042 (50.00%)

| Split Partition | Total Pairs | Positives (label=1) | Negatives (label=0) | Class Ratio (Pos:Neg) | Positive Balance % |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Training Fold (`train`)** | 23,858 | 11,945 | 11,913 | 1:1.00 | 50.07% |
| **Validation Fold (`val`)** | 5,112 | 2,585 | 2,527 | 1:0.98 | 50.57% |
| **Held-Out Test Fold (`test`)** | 5,114 | 2,512 | 2,602 | 1:1.04 | 49.12% |
| **Total** | **34,084** | **17,042** | **17,042** | **1:1.00** | **50.00%** |

### B. Full 1:2 Benchmark (`ddi_ml_features_full_1to2.csv`)
- **Total Pair Candidates:** 51,126
- **Positive Candidates (label = 1, `known_observed_interaction`):** 17,042 (33.33%)
- **Negative Candidates (label = 0, `sampled_unobserved`):** 34,084 (66.67%)

| Split Partition | Total Pairs | Positives (label=1) | Negatives (label=0) | Class Ratio (Pos:Neg) | Positive Balance % |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Training Fold (`train`)** | 35,788 | 11,931 | 23,857 | 1:2.00 | 33.34% |
| **Validation Fold (`val`)** | 7,668 | 2,564 | 5,104 | 1:1.99 | 33.44% |
| **Held-Out Test Fold (`test`)** | 7,670 | 2,547 | 5,123 | 1:2.01 | 33.21% |
| **Total** | **51,126** | **17,042** | **34,084** | **1:2.00** | **33.33%** |

### C. Cold-Start Evaluation Partition Allocation
- **1:1 Cold-Start Allocation:** Train = 23,826 pairs, Cold-Test = 10,258 pairs
- **1:2 Cold-Start Allocation:** Train = 35,193 pairs, Cold-Test = 15,933 pairs

---

## 3. Split Assignment Concordance: 1:1 vs. 1:2 Benchmark Analysis

Item 12 Audit Finding:
- **Shared Pairs:** 34,084 (100% of the 1:1 universe is present in 1:2)
- **Matched Split Concordance:** 18,343 pairs (53.82%)
- **Mismatched Split Assignment:** 15,741 pairs (46.18%)
- **Architectural Rationale:** In `build_full_datasets.py`, candidate lists are shuffled independently (`N = 34,084` vs `N = 51,126`) using fixed `seed = 42`. Because the universe sizes differ, index-based 70/15/15 slicing produces distinct permutations across the two candidate universes.
- **Experimental Protocol Compliance:** As strictly mandated in Phase 3 instructions, **1:1 and 1:2 datasets are NOT combined**. They are treated as two independent experimental benchmarks with separate model training, validation, and test workflows.

---

## 4. Complete Feature Inventory & Statistical Health Check

Inventory of all 23 numerical predictor features passed to machine-learning models:

| # | Feature Name | Dtype | Min | Max | Mean (1:1) | Std (1:1) | Mean (1:2) | Std (1:2) | Missing | Constant Flag |
| :-: | :--- | :---: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :---: |
| 1 | `has_cid_a` | int | 0.0 | 1.0 | 0.7349 | 0.4414 | 0.7227 | 0.4477 | 0 | HEALTHY |
| 2 | `has_cid_b` | int | 0.0 | 1.0 | 0.7984 | 0.4012 | 0.7895 | 0.4077 | 0 | HEALTHY |
| 3 | `both_have_cid` | int | 0.0 | 1.0 | 0.5918 | 0.4915 | 0.5728 | 0.4947 | 0 | HEALTHY |
| 4 | `num_atc_a` | int | 0.0 | 12.0 | 1.0933 | 1.3309 | 1.073 | 1.3194 | 0 | HEALTHY |
| 5 | `num_atc_b` | int | 0.0 | 12.0 | 1.0619 | 1.2164 | 1.0541 | 1.223 | 0 | HEALTHY |
| 6 | `atc_missing_flag` | int | 0.0 | 1.0 | 0.5241 | 0.4994 | 0.5364 | 0.4987 | 0 | HEALTHY |
| 7 | `same_atc_l1` | int | 0.0 | 1.0 | 0.1221 | 0.3274 | 0.1057 | 0.3075 | 0 | HEALTHY |
| 8 | `same_atc_l2` | int | 0.0 | 1.0 | 0.0555 | 0.2289 | 0.0429 | 0.2027 | 0 | HEALTHY |
| 9 | `same_atc_l3` | int | 0.0 | 1.0 | 0.0422 | 0.201 | 0.0319 | 0.1758 | 0 | HEALTHY |
| 10 | `same_atc_l4` | int | 0.0 | 1.0 | 0.0257 | 0.1583 | 0.0186 | 0.1351 | 0 | HEALTHY |
| 11 | `atc_l1_jaccard` | float | 0.0 | 1.0 | 0.0976 | 0.2831 | 0.0833 | 0.263 | 0 | HEALTHY |
| 12 | `atc_l2_jaccard` | float | 0.0 | 1.0 | 0.0437 | 0.1944 | 0.0334 | 0.1704 | 0 | HEALTHY |
| 13 | `atc_l3_jaccard` | float | 0.0 | 1.0 | 0.034 | 0.1737 | 0.0256 | 0.1511 | 0 | HEALTHY |
| 14 | `atc_l4_jaccard` | float | 0.0 | 1.0 | 0.0199 | 0.1322 | 0.0142 | 0.112 | 0 | HEALTHY |
| 15 | `max_atc_prefix_depth` | int | 0.0 | 7.0 | 0.4005 | 1.262 | 0.3256 | 1.1126 | 0 | HEALTHY |
| 16 | `is_c_cardiovascular` | int | 0.0 | 1.0 | 0.2314 | 0.4217 | 0.2353 | 0.4242 | 0 | HEALTHY |
| 17 | `is_n_nervous` | int | 0.0 | 1.0 | 0.2945 | 0.4558 | 0.2957 | 0.4564 | 0 | HEALTHY |
| 18 | `is_b_blood` | int | 0.0 | 1.0 | 0.1083 | 0.3108 | 0.1047 | 0.3062 | 0 | HEALTHY |
| 19 | `is_j_antiinfective` | int | 0.0 | 1.0 | 0.2366 | 0.425 | 0.2282 | 0.4197 | 0 | HEALTHY |
| 20 | `train_degree_drug_a` | int | 0.0 | 608.0 | 76.4216 | 108.7583 | 100.2159 | 137.3287 | 0 | HEALTHY |
| 21 | `train_degree_drug_b` | int | 0.0 | 608.0 | 92.5856 | 140.7278 | 117.8573 | 172.7036 | 0 | HEALTHY |
| 22 | `train_degree_sum` | int | 1.0 | 1183.0 | 169.0072 | 162.1345 | 218.0733 | 201.9429 | 0 | HEALTHY |
| 23 | `train_degree_diff` | int | 0.0 | 608.0 | 122.4332 | 149.16 | 151.7826 | 184.02 | 0 | HEALTHY |

---

## 5. Leakage & Integrity Audit

### 1. Identifier Isolation
- Columns `pair_id`, `drug_a_canonical`, and `drug_b_canonical` are strictly flagged as metadata/identifiers and will be **excluded from feature tensor $X$**.
- Categorical drug string names are never converted to arbitrary label-encoded integers that could act as proxy row IDs.

### 2. Target Leakage Prevention
- Prohibited columns audited: `interaction_outcomes`, `interaction_outcome_count`, `outcome`, `severity`, `description`, `target`, `interaction_type`.
- **Audit Result:** Zero prohibited clinical description/severity columns exist in `ddi_ml_features_full_1to1.csv` or `ddi_ml_features_full_1to2.csv`.

### 3. Graph Degree Topology Leakage Prevention
- `train_degree_drug_a`, `train_degree_drug_b`, `train_degree_sum`, and `train_degree_diff` are computed **strictly on pairs in `split == 'train'`**.
- In validation, test, and cold-start test sets, degree values reflect purely the interactions observed inside the training fold.
- Zero future topology is leaked into the feature matrices.

### 4. Canonical Ordering Contract
- Asserts `drug_a_canonical < drug_b_canonical` on all 34,084 rows in 1:1 and all 51,126 rows in 1:2.
- **Audit Result:** Exactly 0 violations detected.

---

## 6. Pre-Training Checklist Confirmation

- [x] Exact train/val/test row counts verified.
- [x] Exact positive/negative counts verified across all splits.
- [x] Class balance documented (50:50 for 1:1, 33:67 for 1:2).
- [x] All 23 feature columns inventoried with data types and distributions.
- [x] Missing values verified to be exactly 0 across all features.
- [x] Near-constant features audited and verified to carry valid sparse signal (e.g. `same_atc_l4`).
- [x] Duplicate feature rows verified to be 0.
- [x] Suspicious identifiers safely quarantined.
- [x] Target-derived features confirmed absent.
- [x] Split and degree leakage confirmed absent.
- [x] Concordance across 1:1 and 1:2 analyzed and documented.

**Conclusion:** The datasets satisfy all strict safety and methodological criteria. Phase 3.1 model training is cleared to begin.
