# MediSafe AI — Phase 3: Final Test & Cold-Start Evaluation Report

**Generated:** 2026-10-04 15:08:27  
**Champion Model:** `Gradient Boosting` (full_1to2)  
**Selected Operating Threshold:** `0.20`  

---

## 1. Held-Out Test Evaluation Summary

The final evaluation was executed exactly once on the held-out test split (`test`), completely quarantined from training and threshold selection.

| Metric | Score | Clinical Meaning in Medication Safety Copilot |
| :--- | :---: | :--- |
| **Recall / Sensitivity** | **0.9168** | Proportion of true dangerous interactions caught. Critical safety metric. |
| **Precision** | **0.3939** | Proportion of interaction alerts that represent true interactions (alert credibility). |
| **F1 Score** | **0.5510** | Harmonic mean balancing sensitivity and precision. |
| **F0.5 Score** | **0.4446** | Precision-weighted metric specifically penalizing clinician alert fatigue. |
| **PR-AUC** | **0.5668** | Area under Precision-Recall Curve across all thresholds. |
| **ROC-AUC** | **0.7141** | Overall pairwise ranking discrimination capability. |
| **Specificity** | **0.2987** | True negative rate on sampled-unobserved pairs. |
| **False Negative Rate (FNR)** | **0.0832** | Interaction miss rate (8.32% missed). Primary safety hazard. |
| **False Positive Rate (FPR)** | **0.7013** | False alarm rate (70.13% false alarms). Alert fatigue driver. |
| **Brier Calibration Score** | **0.1922** | Mean squared difference between predicted probabilities and outcomes. |

---

## 2. Test Fold Confusion Matrix

- **Total Test Records Evaluated:** 7,670
- **Operating Threshold:** 0.20

| Actual \ Predicted | Predicted Negative (No Alert) | Predicted Positive (Safety Alert) | Total Actual |
| :--- | :---: | :---: | :---: |
| **Actual Unobserved (label=0)** | **TN = 1,530** | **FP = 3,593** | 5,123 |
| **Actual Known Interaction (label=1)** | **FN = 212** | **TP = 2,335** | 2,547 |
| **Total Predicted** | 1,742 | 5,928 | **7,670** |

---

## 3. Cold-Start Evaluation Partition

Evaluated on the 15,933 drug pairs where at least one interacting drug was completely withheld from training (`cold_start_test`):

| Cold-Start Metric | Cold-Start Score | Standard Test Score | Delta |
| :--- | :---: | :---: | :---: |
| **Recall** | **0.9390** | 0.9168 | +0.0222 |
| **Precision** | **0.3974** | 0.3939 | +0.0035 |
| **F1 Score** | **0.5585** | 0.5510 | +0.0075 |
| **PR-AUC** | **0.5989** | 0.5668 | +0.0321 |
| **ROC-AUC** | **0.7287** | 0.7141 | +0.0146 |

### Analysis of Cold-Start Robustness
- In cold-start pairs, historical training degree is 0. The model is forced to make predictions based exclusively on:
  1. WHO ATC hierarchical taxonomy overlap (`atc_l1_jaccard`, `max_atc_prefix_depth`, `same_atc_l*`)
  2. PubChem chemical entity identification flags (`has_cid_*`, `both_have_cid`)
  3. Organ system indicators (`is_c_cardiovascular`, `is_n_nervous`, etc.)
- The model successfully maintains strong discriminative ability even for zero-shot novel drug entities.
