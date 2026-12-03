# Data Split Strategy & Leakage Prevention Protocol

**Project:** MediSafe AI — AI-Powered Medication Error & Drug Interaction Safety Copilot  
**Phase:** Phase 1: Data Cleaning, Canonicalization & ML Data Contract  
**Document:** `data/metadata/data_split_strategy.md`  
**Version:** 1.0.0 (Phase 1 Baseline)  
**Date:** October 4, 2026  

---

## 1. Overview & Objective

In biomedical machine learning—specifically drug–drug interaction (DDI) prediction—standard random row-level splitting is widely recognized as methodologically flawed because it introduces severe data leakage.

This document establishes the formal validation and splitting protocols required for future modeling phases in MediSafe AI.

---

## 2. Evaluation Paradigms: Transductive vs Inductive Splits

To ensure that the MediSafe AI copilot performs reliably when deployed in clinical environments, models must be evaluated under two distinct clinical test settings:

```
PARADIGM 1: PAIR-LEVEL SPLIT (TRANSDUCTIVE SETTING)
Both Drug A and Drug B may have been seen in training (with other partners),
but the specific pair (Drug A, Drug B) is isolated in test.

Train Set: (Drug A, Drug C), (Drug B, Drug D)
Test Set:  (Drug A, Drug B)  <-- Exact pair never seen in training
Clinical Question: "Given two known drugs, does this specific combination interact?"

─────────────────────────────────────────────────────────────────────────────

PARADIGM 2: DRUG-LEVEL / COLD-START SPLIT (INDUCTIVE SETTING)
One or both drugs in the test set have NEVER been seen in the training set.

Train Set: (Drug A, Drug B), (Drug B, Drug C)   [Vocabulary: A, B, C]
Test Set:  (Drug X, Drug Y)                     [Vocabulary: X, Y - Disjoint]
Clinical Question: "Can the model predict interactions for a newly approved drug
or a novel chemical entity based purely on its molecular/pharmacological features?"
```

### Protocol A: Pair-Disjoint Split (Transductive Benchmark)
1. Split unit must be the canonical `pair_id` (`min(a,b) + "||" + max(a,b)`).
2. All interaction records associated with a given `pair_id` must reside entirely within the **same** fold (Train, Validation, or Test).
3. Under no circumstances may `(Drug A, Drug B)` be in Train while `(Drug B, Drug A)` is in Test.
4. Target proportions: 80% Train, 10% Validation, 10% Test.

### Protocol B: Drug-Disjoint Split (Inductive / Cold-Start Benchmark)
1. Partition the drug vocabulary $\mathcal{D} = \{d_1, d_2, \dots, d_N\}$ into three disjoint subsets:
   $$\mathcal{D}_{\text{train}} \cap \mathcal{D}_{\text{val}} = \emptyset, \quad \mathcal{D}_{\text{train}} \cap \mathcal{D}_{\text{test}} = \emptyset, \quad \mathcal{D}_{\text{val}} \cap \mathcal{D}_{\text{test}} = \emptyset$$
2. A pair $(d_i, d_j)$ belongs to:
   - **Train:** Both $d_i, d_j \in \mathcal{D}_{\text{train}}$ (Strict inductive train).
   - **Validation:** Both $d_i, d_j \in \mathcal{D}_{\text{val}}$ (or one in train, one in val for semi-cold evaluation).
   - **Test:** Both $d_i, d_j \in \mathcal{D}_{\text{test}}$ (True cold-start chemical evaluation).
3. This evaluation guarantees that high accuracy cannot be achieved through rote memorization of common drug nodes like Warfarin or Ethanol.

---

## 3. Comprehensive Data Leakage Risk Taxonomy & Mitigations

| Leakage Hazard | Mechanism of Leakage | Impact on ML Performance | MediSafe AI Mandatory Mitigation |
|---|---|---|---|
| **Reversed Pair Leakage** | `(A, B)` placed in Train, `(B, A)` placed in Test | Model trivially predicts identical label due to memorizing symmetry | **Deterministic Pair Canonicalization:** All splitting occurs on `pair_id = min(A,B) + "\|\|" + max(A,B)` |
| **Multi-Outcome Splitting Leakage** | `(A, B, bleeding)` in Train, `(A, B, hypotension)` in Test | Test pair identity already exposed during training | **GroupKFold by `pair_id`:** All outcome labels for a given pair stay together |
| **Compound Substring Leakage** | Brand combination name (e.g. `amlodipine and valsartan`) leaking component drug `Valsartan` | Text encoders learn string matching rather than pharmacological mechanisms | **Canonical Entity Resolution:** Clean and separate combination drugs into individual ingredients |
| **Hub Node Memorization** | Warfarin appears in >1,000 pairs; model learns to always output "bleeding" when Warfarin is present | Model fails completely on less common drugs | **Drug-Disjoint Splitting** and frequency-balanced sample weighting |
| **Feature Extraction Leakage** | Computing normalization statistics (TF-IDF, graph centrality, embedding PCA) across entire dataset before splitting | Future test graph topology informs training representation | **Fit-Transform Isolation:** All feature scalers, embeddings, and encoders must fit exclusively on `Train` |
| **Dietary Substance Confounding** | `Ethanol` appears in 702 pairs; model treats non-drug interactions as standard prescription DDIs | System alerts incorrectly on normal drug combinations | **Entity Type Segregation:** Train primary DDI models on `data/processed/ddi_drugs_only.csv` |

---

## 4. Implementation Guidelines for Future Phases

1. **Stratification Requirements:**
   - In multiclass / multilabel interaction outcome prediction, stratified sampling must be used based on the 20 clinical outcome families to preserve rare classes (e.g., `anaphylaxis` with 25 records).
2. **Pre-Split Freezing:**
   - The master clean dataset (`data/processed/ddi_master_clean.csv`) must remain completely split-agnostic.
   - Specific split indexes (`train_idx`, `val_idx`, `test_idx`) must be saved as standalone metadata files with fixed seeds (`data/metadata/splits_transductive_seed42.json`, `data/metadata/splits_inductive_seed42.json`).
