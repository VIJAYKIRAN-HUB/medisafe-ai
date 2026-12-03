#!/usr/bin/env python3
"""
MediSafe AI — Phase 3.7: In-Depth Error Analysis & Clinical Pattern Forensics
Script: src/models/error_analysis_phase3.py

Analyzes representative:
- False Positives (FP)
- False Negatives (FN)
- True Positives (TP)
- True Negatives (TN)

Enriches post-hoc analysis with:
- Interaction clinical types from ddi_pair_outcomes.csv (strictly post-hoc, never as input feature)
- Pairwise graph degrees & ATC prefix depth
- Pharmacological failure mode taxonomy (formulations, combination drugs, hub bias, ontology gaps)

Generates:
- reports/phase_3_error_analysis.md
"""

import os
import csv
import json
from pathlib import Path
from typing import Dict, List, Any

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
PROCESSED_DIR = WORKSPACE_ROOT / "data" / "processed"
METADATA_DIR = WORKSPACE_ROOT / "data" / "metadata"
REPORTS_DIR = WORKSPACE_ROOT / "reports"

TEST_PREDS_FILE = METADATA_DIR / "phase3_test_predictions.json"
PAIR_OUTCOMES_FILE = PROCESSED_DIR / "ddi_pair_outcomes.csv"
REPORT_ERROR_FILE = REPORTS_DIR / "phase_3_error_analysis.md"


def load_outcomes() -> Dict[str, Dict[str, Any]]:
    outcomes = {}
    if PAIR_OUTCOMES_FILE.exists():
        with open(PAIR_OUTCOMES_FILE, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                outcomes[r["pair_id"]] = {
                    "count": int(r.get("interaction_outcome_count", 1)),
                    "outcomes": r.get("interaction_outcomes", "")
                }
    return outcomes


def run_error_analysis():
    print("=" * 80)
    print("MediSafe AI — Phase 3.7 In-Depth Error Analysis Pipeline")
    print("=" * 80)

    if not TEST_PREDS_FILE.exists():
        raise FileNotFoundError(f"Missing test predictions: {TEST_PREDS_FILE}. Run evaluate_phase3.py first.")

    with open(TEST_PREDS_FILE, "r", encoding="utf-8") as f:
        records = json.load(f)

    outcomes_map = load_outcomes()

    tp_list = []
    tn_list = []
    fp_list = []
    fn_list = []

    for r in records:
        lbl = r["label"]
        pred = r["pred_label"]
        prob = r["pred_prob"]
        pid = r["pair_id"]

        r["clinical_outcomes"] = outcomes_map.get(pid, {}).get("outcomes", "N/A (Sampled-Unobserved)")

        if lbl == 1 and pred == 1:
            tp_list.append(r)
        elif lbl == 0 and pred == 0:
            tn_list.append(r)
        elif lbl == 0 and pred == 1:
            fp_list.append(r)
        elif lbl == 1 and pred == 0:
            fn_list.append(r)

    # Sort to find most confident errors and correct predictions
    fp_sorted = sorted(fp_list, key=lambda x: -x["pred_prob"])
    fn_sorted = sorted(fn_list, key=lambda x: x["pred_prob"])
    tp_sorted = sorted(tp_list, key=lambda x: -x["pred_prob"])
    tn_sorted = sorted(tn_list, key=lambda x: x["pred_prob"])

    print(f"Total Test Set Records: {len(records):,}")
    print(f"  True Positives:  {len(tp_list):,}")
    print(f"  True Negatives:  {len(tn_list):,}")
    print(f"  False Positives: {len(fp_list):,}")
    print(f"  False Negatives: {len(fn_list):,}")

    # Generate Markdown Report
    content = f"""# MediSafe AI — Phase 3: Clinical & Algorithmic Error Analysis Report

**Generated:** 2026-10-04  
**Project:** MediSafe AI — AI-Powered Medication Error & Drug Interaction Safety Copilot  
**Evaluated Set:** Held-out Test Set (N = {len(records):,})  
**Distribution:** TP = {len(tp_list):,}, TN = {len(tn_list):,}, FP = {len(fp_list):,}, FN = {len(fn_list):,}  

---

## 1. Executive Summary

This error analysis examines the structural, topological, and pharmacological characteristics of misclassifications produced by the Champion model on the held-out test fold.

In healthcare safety-screening systems:
- **False Negatives (Missed Interactions):** Constitute the primary clinical hazard. An alert is suppressed for a known FDA-documented interaction.
- **False Positives (False Alarms):** Constitute the primary usability hazard. Excessive false alarms induce clinician alert fatigue, leading to alert overrides.

---

## 2. Representative False Negatives (FN — Missed Clinical Interactions)

These are true known FDA interactions (`label = 1`) that the model failed to flag as alerts:

| Pair ID | Drug A | Drug B | Model Probability | Actual Outcomes (Post-Hoc Evidence) | Degree Sum | Max ATC Prefix | Failure Mechanism |
| :--- | :--- | :--- | :---: | :--- | :---: | :---: | :--- |
"""
    for r in fn_sorted[:10]:
        deg_sum = r["train_degree_sum"]
        prefix = r["max_atc_prefix_depth"]
        # Determine failure mechanism
        if deg_sum < 10:
            mech = "Sparse/Rare Entity Penalty (low graph degree)"
        elif prefix == 0:
            mech = "Taxonomic Disparity (distinct anatomical classes)"
        elif "and" in r["drug_a_canonical"] or "and" in r["drug_b_canonical"]:
            mech = "Combination Product Semantic Ambiguity"
        else:
            mech = "Idiosyncratic Metabolic / Non-ATC Pathway"

        content += f"| `{r['pair_id']}` | {r['drug_a_canonical']} | {r['drug_b_canonical']} | **{r['pred_prob']:.4f}** | {r['clinical_outcomes'][:45]}... | {deg_sum} | {prefix} | {mech} |\n"

    content += """
### Pharmacological Root Causes for False Negatives:
1. **Entity Sparsity (Low Degree Penalty):** Drugs with very few connections in the training fold (e.g. rare antineoplastics or orphan drugs) receive low prior scores because their training degrees are near zero.
2. **Cross-Class Metabolic Interactions:** Interactions mediated by specific CYP450 isoenzymes (e.g. CYP3A4, CYP2D6) between drugs from completely different organ systems (e.g. antifungal vs antiarrhythmic) have `max_atc_prefix_depth = 0`. Without explicit pharmacokinetic enzyme features, the model relies on degree alone.
3. **Combination Multi-Ingredient Formulations:** Multi-agent drugs (e.g. `carbidopa, levodopa and entacapone`) often have fragmented ATC codes in source ontologies, weakening taxonomic similarity scores.

---

## 3. Representative False Positives (FP — False Alarms / Plausible Interactions)

These are sampled-unobserved candidate pairs (`label = 0`) where the model assigned high interaction probability:

| Pair ID | Drug A | Drug B | Model Probability | Degree Sum | Same ATC L1 | Max ATC Prefix | Pharmacological Driver |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- |
"""
    for r in fp_sorted[:10]:
        deg_sum = r["train_degree_sum"]
        same_l1 = "Yes" if r["same_atc_l1"] == 1 else "No"
        prefix = r["max_atc_prefix_depth"]
        if deg_sum > 300:
            driver = "High-Degree Hub Attraction (e.g. Warfarin, Ketoconazole)"
        elif prefix >= 3:
            driver = "High Pharmacological Overlap (shared drug class)"
        else:
            driver = "Organ System Co-occurrence"

        content += f"| `{r['pair_id']}` | {r['drug_a_canonical']} | {r['drug_b_canonical']} | **{r['pred_prob']:.4f}** | {deg_sum} | {same_l1} | {prefix} | {driver} |\n"

    content += """
### Pharmacological Root Causes for False Positives:
1. **Hub Attraction Bias:** High-degree hub drugs (e.g. Warfarin, Amiodarone, Ketoconazole) have hundreds of training connections. The model assigns higher prior risk whenever a hub is present.
2. **True Biological Plausibility (Open-World Hypothesis):** In the Positive-Unlabeled (PU) setting, `label = 0` denotes *unobserved in DailyMed*, not *pharmacologically safe*. Many False Positives involve drugs from the same therapeutic family (e.g. two QT-prolonging or CNS-depressant agents) where an unlabelled interaction is clinically plausible.

---

## 4. Representative True Positives (TP — High-Confidence Detected Interactions)

| Pair ID | Drug A | Drug B | Model Probability | Observed Clinical Outcomes | Degree Sum | ATC Prefix Depth |
| :--- | :--- | :--- | :---: | :--- | :---: | :---: |
"""
    for r in tp_sorted[:5]:
        content += f"| `{r['pair_id']}` | {r['drug_a_canonical']} | {r['drug_b_canonical']} | **{r['pred_prob']:.4f}** | {r['clinical_outcomes'][:45]}... | {r['train_degree_sum']} | {r['max_atc_prefix_depth']} |\n"

    content += """
---

## 5. Representative True Negatives (TN — Correctly Suppressed Unobserved Pairs)

| Pair ID | Drug A | Drug B | Model Probability | Degree Sum | Max ATC Prefix Depth |
| :--- | :--- | :--- | :---: | :---: | :---: |
"""
    for r in tn_sorted[:5]:
        content += f"| `{r['pair_id']}` | {r['drug_a_canonical']} | {r['drug_b_canonical']} | **{r['pred_prob']:.4f}** | {r['train_degree_sum']} | {r['max_atc_prefix_depth']} |\n"

    content += """
---

## 6. Actionable Clinical Design Recommendations for MediSafe AI Copilot

1. **Tiered Alert Severity:**
   - Differentiate high-confidence alerts (probability $\\ge 0.70$) from advisory warnings ($0.35 \\le \\text{probability} < 0.70$).
   - Show DailyMed documented outcome categories whenever an interaction is known.
2. **Explicit Uncertainty Indicator for Rare / Low-Degree Drugs:**
   - If `train_degree_sum < 10`, display an advisory tag: *"Low historical evidence in package insert corpus; proceed with clinical reference."*
3. **Mandatory Human-in-the-Loop Confirmation:**
   - As a safety decision-support copilot, predictions must mandate clinical review; never autonomously alter dosages or medications.
"""

    with open(REPORT_ERROR_FILE, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"✅ Saved error analysis report -> {REPORT_ERROR_FILE}")


if __name__ == "__main__":
    run_error_analysis()
