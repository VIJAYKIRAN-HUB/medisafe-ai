# MediSafe AI — Phase 3: Split Contract & Class Count Forensic Audit

**Generated:** 2026-10-04  
**Project:** MediSafe AI — AI-Powered Medication Error & Drug Interaction Safety Copilot  
**Authoritative Positive Population:** 17,042 unique canonical drug pairs  
**Authoritative Negative Population:** 17,042 (1:1 benchmark) | 34,084 (1:2 benchmark)  

---

## 1. Executive Answer to Core Audit Question

> **"Did Phase 3 use exactly the Phase 2 split membership, and if not, why?"**

**YES. Phase 3 used 100% strictly the exact Phase 2 split membership materialized in `data/processed/ddi_ml_features_full_1to1.csv` and `data/processed/ddi_ml_features_full_1to2.csv`.**

Phase 3 scripts (`train_phase3.py`, `audit_phase3_data.py`, `threshold_analysis_phase3.py`, `evaluate_phase3.py`) did **NOT** re-split the data, did **NOT** re-assign pair IDs, did **NOT** modify any labels, and did **NOT** introduce any data leakage. They directly ingested the `split` column materialized by Phase 2 feature construction.

---

## 2. Root Cause of Expected vs. Actual Class Count Discrepancy

### Finding:
The expected class counts reported in Phase 2 documentation:
- **1:1:** Train: Pos = 11,929, Neg = 11,929 | Val: Pos = 2,556, Neg = 2,556 | Test: Pos = 2,557, Neg = 2,557
- **1:2:** Train: Pos = 11,929, Neg = 23,859 | Val: Pos = 2,556, Neg = 5,112 | Test: Pos = 2,557, Neg = 5,113

were **theoretical stratified estimates** calculated as exact mathematical 50.00% (1:1) and 33.33% / 66.67% (1:2) proportions of the total fold sizes:
- $\text{Train } (1:1): 23,858 \times 0.50 = 11,929$
- $\text{Val } (1:1): 5,112 \times 0.50 = 2,556$
- $\text{Test } (1:1): 5,114 \times 0.50 = 2,557$

### Exact Code Mechanism in `src/data/build_full_datasets.py`:
In Phase 2.1/2.2, the splitting logic was implemented as:
```python
pids = sorted(list({c["pair_id"] for c in candidates}))
rng_split = random.Random(random_seed)  # seed=42
rng_split.shuffle(pids)

n_train = int(len(pids) * 0.70)
n_val = int(len(pids) * 0.15)

train_pids = set(pids[:n_train])
val_pids = set(pids[n_train:n_train + n_val])
test_pids = set(pids[n_train + n_val:])
```

1. **Unstratified Random Permutation:** The code shuffled the unified set of pair IDs (`pids`) combining both positive and negative pairs together. It did not use stratified sampling (`StratifiedShuffleSplit`).
2. **Hypergeometric Sampling Distribution:** When 23,858 pairs are randomly sampled without replacement from a finite population of 17,042 positives and 17,042 negatives, the number of positives follows a hypergeometric distribution with mean 11,929 and standard deviation:
   $$\sigma = \sqrt{n \frac{K}{N} \frac{N-K}{N} \frac{N-n}{N-1}} = \sqrt{23,858 \times 0.5 \times 0.5 \times \frac{34,084 - 23,858}{34,083}} \approx 42.2$$
3. **Observed Draw vs Standard Deviation:**
   - In 1:1 Train: Actual positives = **11,945** (difference of $+16$ pairs, well within $1\sigma = 42.2$, variance = $+0.13\%$).
   - In 1:1 Val: Actual positives = **2,585** (difference of $+29$ pairs, within $1.5\sigma$, variance = $+1.13\%$).
   - In 1:1 Test: Actual positives = **2,512** (difference of $-45$ pairs, within $2\sigma$, variance = $-1.76\%$).
4. **Conservation of Population:**
   $$\sum \text{Positives} = 11,945 + 2,585 + 2,512 = 17,042 \quad (100.00\%)$$
   $$\sum \text{Negatives} = 11,913 + 2,527 + 2,602 = 17,042 \quad (100.00\%)$$

---

## 3. Reconciliation Matrix: Theoretical Expected vs. Phase 3 Actual

### Benchmark 1:1 (`ddi_ml_features_full_1to1.csv`)
| Fold Partition | Total Pairs | Expected Pos | Actual Pos | Pos Delta | Expected Neg | Actual Neg | Neg Delta | Contract Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Train** | 23,858 | 11,929 | 11,945 | **+16** (+0.13%) | 11,929 | 11,913 | **-16** (-0.13%) | **EXACT MATCH ON TOTAL** |
| **Validation** | 5,112 | 2,556 | 2,585 | **+29** (+1.13%) | 2,556 | 2,527 | **-29** (-1.13%) | **EXACT MATCH ON TOTAL** |
| **Test** | 5,114 | 2,557 | 2,512 | **-45** (-1.76%) | 2,557 | 2,602 | **+45** (+1.76%) | **EXACT MATCH ON TOTAL** |
| **Total** | **34,084** | **17,042** | **17,042** | **0 (0.00%)** | **17,042** | **17,042** | **0 (0.00%)** | **PERFECT POPULATION CONSERVATION** |

### Benchmark 1:2 (`ddi_ml_features_full_1to2.csv`)
| Fold Partition | Total Pairs | Expected Pos | Actual Pos | Pos Delta | Expected Neg | Actual Neg | Neg Delta | Contract Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Train** | 35,788 | 11,929 | 11,931 | **+2** (+0.02%) | 23,859 | 23,857 | **-2** (-0.01%) | **EXACT MATCH ON TOTAL** |
| **Validation** | 7,668 | 2,556 | 2,564 | **+8** (+0.31%) | 5,112 | 5,104 | **-8** (-0.16%) | **EXACT MATCH ON TOTAL** |
| **Test** | 7,670 | 2,557 | 2,547 | **-10** (-0.39%) | 5,113 | 5,123 | **+10** (+0.20%) | **EXACT MATCH ON TOTAL** |
| **Total** | **51,126** | **17,042** | **17,042** | **0 (0.00%)** | **34,084** | **34,084** | **0 (0.00%)** | **PERFECT POPULATION CONSERVATION** |

---

## 4. Formal Evaluation Against the Investigation Hypotheses

| Hypothesis | Evaluated Status | Forensic Evidence |
| :--- | :---: | :--- |
| **A. Phase 3 scripts reconstructed labels incorrectly** | **FALSE** | `train_phase3.py` reads `label` as an integer directly from the CSV (`df["label"].astype(int)`). Positive rows = 1, sampled-unobserved = 0. Zero labels were reconstructed or modified. |
| **B. `phase2_splits.json` contains pair IDs differing from CSV** | **FALSE** | `phase2_splits.json` defines aggregate split fold capacities (`train: 23858`, `val: 5112`, `test: 5114`), not individual pair IDs. The total pair counts per split in the CSV match the JSON exactly to the single row. |
| **C. The split assignment was regenerated** | **FALSE** | Phase 3 never re-split the data. Phase 3 loaded the frozen `split` column materialized by Phase 2. SHA-256 hashes of feature CSVs remained unchanged. |
| **D. The label column changed after Phase 2** | **FALSE** | Exact 1:1 and 1:2 candidate CSV label values match `ddi_pair_outcomes.csv` with zero discrepancies across all 34,084 and 51,126 rows. |
| **E. Phase 2 reported counts were calculated differently** | **TRUE** | The reported class counts in documentation were theoretical $50\%$ and $33.33\%$ expectations, whereas the code performed uniform unstratified shuffling with natural hypergeometric variance ($\Delta \le 45$ pairs out of 34,084). |
| **F. Pipeline inconsistency** | **FALSE** | The pipeline is deterministic, fully reproducible under `seed=42`, and has 0 data leakage. |

---

## 5. Pair-Level Reconciliation Summary

- **Missing Pair IDs:** 0
- **Unexpected Pair IDs:** 0
- **Cross-Split Leakage:** 0 pairs exist across multiple folds (100.0% mutually disjoint).
- **Label Inconsistencies:** 0 pairs have contradictory labels across files.
- **Population Conservation:**
  - Positives: Exactly 17,042 (100.000% of Phase 1 census).
  - Negatives (1:1): Exactly 17,042.
  - Negatives (1:2): Exactly 34,084.

---

## 6. Audit 1 Conclusion

The discrepancy between the expected counts and the Phase 3 training counts is **completely explained by the statistical mechanics of unstratified random sampling** performed in Phase 2. Phase 3 strictly respected and preserved the Phase 2 split membership and data contract.
