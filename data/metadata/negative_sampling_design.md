# Negative Sampling Design & Protocol Specification

**Project:** MediSafe AI — AI-Powered Medication Error & Drug Interaction Safety Copilot  
**Phase:** Phase 1: Data Cleaning, Canonicalization & ML Data Contract  
**Document:** `data/metadata/negative_sampling_design.md`  
**Version:** 1.0.0 (Phase 1 Specification)  
**Date:** October 4, 2026  

---

## 1. The Fundamental Open-World Assumption in Pharmacology

In pharmacological machine learning and clinical safety applications, datasets derived from regulatory drug labels (such as the FDA DailyMed Structured Product Labeling corpus) operate under the **Positive-Unlabeled (PU) / Open-World Assumption**:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        ALL POSSIBLE DRUG PAIRS                         │
│                                                                        │
│  ┌──────────────────────────────┐  ┌────────────────────────────────┐  │
│  │   OBSERVED INTERACTIONS      │  │      UNOBSERVED PAIRS          │  │
│  │                              │  │                                │  │
│  │   Label: 1                   │  │   Label: 0 (Sampled-Unobserved)│  │
│  │   (Documented in FDA labels) │  │   ┌──────────────┐             │  │
│  │                              │  │   │ Truly Safe   │   Unknown   │  │
│  │                              │  │   │ Combinations │ Interaction │  │
│  │                              │  │   └──────────────┘             │  │
│  └──────────────────────────────┘  └────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────────────┘
```

### The Cardinal Rule of MediSafe AI
> [!CRITICAL]
> **NEVER call an unobserved drug pair "safe".**  
> In all ML datasets, contracts, feature schemas, and documentation across MediSafe AI:  
> - `1 = observed/known interaction`  
> - `0 = sampled-unobserved pair`  
> Under no circumstances may a target label `0` be designated as `"clinically safe"`, `"non-interacting"`, or `"verified benign"`.

An unobserved pair in DailyMed simply indicates that the pair was not documented in the package inserts reviewed at the time of extraction. The absence of documentation may occur because:
1. The drugs are rarely co-prescribed in clinical practice.
2. Clinical trials did not specifically study co-administration of that specific pair.
3. The adverse effect was under-reported in post-marketing surveillance.
4. The combination is genuinely pharmacologically inert / benign.

Failing to maintain this distinction introduces severe liability and false reassurance in healthcare decision support.

---

## 2. Requirements for Future Negative Sampling (Phase 3 Roadmap)

When binary classification models or positive-unlabeled (PU) learning models are developed in future phases, the negative sampling pipeline must strictly satisfy the following seven engineering requirements:

### Requirement 1: Sample Exclusively from Canonical Drug Pairs
- All negative pairs $(d_i, d_j)$ must be drawn from the verified canonical drug vocabulary defined in `data/processed/drug_master.csv`.
- Entities categorized as `food`, `ion`, `mineral`, or `chemical` must not be randomly paired to form pseudo-negative pharmaceutical pairs unless specifically designing lifestyle interaction tests.

### Requirement 2: Strict Exclusion of All Observed Positive Pairs
- Let $\mathcal{P}^+ = \{\text{pair\_id} \mid \text{known\_interaction} = 1\}$.
- A candidate pair $(d_i, d_j)$ with canonical ID $k = \min(d_i, d_j) \mathbin{\Vert} \max(d_i, d_j)$ is valid as a candidate negative **if and only if** $k \notin \mathcal{P}^+$.
- The exclusion check must be performed symmetrically against the canonical `pair_id` set, ensuring that no pair that is positive in either direction $(d_i, d_j)$ or $(d_j, d_i)$ enters the negative sample pool.

### Requirement 3: Avoid Duplicate and Reversed Pairs
- The negative sampling process must operate directly on canonicalized pair representations (`pair_id`).
- Under no circumstances should $(A, B)$ and $(B, A)$ both be sampled as separate negative records.

### Requirement 4: Explicit Control of the Positive-to-Negative Ratio
- The sampler must expose a configurable parameter `ratio_neg_to_pos` (e.g., $1.0$ for balanced $1:1$ training, $3.0$ or $5.0$ for more realistic imbalanced clinical distributions).
- A 1:1 ratio is recommended for initial representation learning; however, downstream evaluation must test robustness on realistic class imbalance.

### Requirement 5: Deterministic Random Seed Control
- Every negative sampling execution must require an explicit integer seed parameter (`seed=42`).
- The seed, sampling algorithm version, and timestamp must be logged into the dataset metadata manifest.

### Requirement 6: Full Reproducibility
- The negative sampler must output an immutable artifact:
  `data/processed/ddi_sampled_negatives.csv`
- The file must record:
  - `pair_id`
  - `drug_a_canonical`
  - `drug_b_canonical`
  - `label = 0` (annotated as `"sampled-unobserved"`)
  - `sampling_method`
  - `random_seed`

### Requirement 7: Evaluation of Sampling Bias
- Naive random uniform sampling from a bipartite graph suffers from **degree-distribution bias** (hub bias): drugs with few interactions are over-sampled as negatives, while highly interacting drugs (like Warfarin) are rarely sampled as negatives.
- The future pipeline must evaluate two sampling paradigms:
  1. **Uniform Random Sampling:** Random pair generation from the unlinked complement graph.
  2. **Degree-Matched Negative Sampling:** Sampling negative partners conditioned on drug frequency to ensure the model does not merely learn marginal drug frequencies instead of pair-specific mechanisms.
  3. **ATC-Dissimilar vs ATC-Similar Sampling:** Evaluating whether negative pairs with similar anatomical targets (same ATC level 1/2) provide harder, more informative negative boundaries than pharmacologically unrelated pairs.

---

## 3. Machine Learning Contract Summary

| Target Value | Label Definition | Permitted Clinical Interpretation | Prohibited Clinical Interpretation |
|:---:|---|---|---|
| **`1`** | `known_interaction` | Documented interaction in FDA DailyMed package insert corpus | Guaranteed severity, fatal in 100% of patients |
| **`0`** | `sampled-unobserved` | Not observed / not documented in source training corpus | Safe, harmless, non-interacting, approved combination |
