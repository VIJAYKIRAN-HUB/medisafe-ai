#!/usr/bin/env python3
"""
MediSafe AI — Phase 3.3: Operating Threshold Analysis & Safety Tuning
Script: src/models/threshold_analysis_phase3.py

Evaluates multiple probability thresholds using ONLY the validation set.
Thresholds evaluated: 0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90

Generates:
- data/metadata/phase3_threshold_analysis.json
- Comprehensive threshold tables for validation fold
- Transparent selection of operating threshold for safety-oriented decision support
"""

import os
import csv
import json
import numpy as np
from pathlib import Path
from typing import Dict, List, Any

from sklearn.metrics import (
    confusion_matrix, accuracy_score, precision_score, recall_score,
    f1_score, fbeta_score
)

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
PROCESSED_DIR = WORKSPACE_ROOT / "data" / "processed"
METADATA_DIR = WORKSPACE_ROOT / "data" / "metadata"

FEAT_1TO1_FILE = PROCESSED_DIR / "ddi_ml_features_full_1to1.csv"
FEAT_1TO2_FILE = PROCESSED_DIR / "ddi_ml_features_full_1to2.csv"
VAL_PREDS_DIR = METADATA_DIR / "phase3_val_predictions"
OUT_FILE = METADATA_DIR / "phase3_threshold_analysis.json"

THRESHOLDS = [0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90]


def load_val_labels(feat_file: Path) -> np.ndarray:
    labels = []
    with open(feat_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            if r["split"] == "val":
                labels.append(int(r["label"]))
    return np.array(labels, dtype=np.int32)


def evaluate_threshold_sweep(y_val: np.ndarray, y_prob: np.ndarray, model_name: str, benchmark: str) -> List[Dict[str, Any]]:
    table = []
    for t in THRESHOLDS:
        y_pred = (y_prob >= t).astype(int)
        tn, fp, fn, tp = confusion_matrix(y_val, y_pred, labels=[0, 1]).ravel()

        acc = accuracy_score(y_val, y_pred)
        prec = precision_score(y_val, y_pred, zero_division=0)
        rec = recall_score(y_val, y_pred, zero_division=0)
        f1 = f1_score(y_val, y_pred, zero_division=0)
        f05 = fbeta_score(y_val, y_pred, beta=0.5, zero_division=0)
        spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
        fnr = fn / (fn + tp) if (fn + tp) > 0 else 0.0

        table.append({
            "threshold": round(t, 2),
            "accuracy": round(float(acc), 4),
            "precision": round(float(prec), 4),
            "recall": round(float(rec), 4),
            "f1": round(float(f1), 4),
            "f0.5": round(float(f05), 4),
            "specificity": round(float(spec), 4),
            "false_positive_rate": round(float(fpr), 4),
            "false_negative_rate": round(float(fnr), 4),
            "tp": int(tp),
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn)
        })
    return table


def select_safety_optimal_threshold(threshold_table: List[Dict[str, Any]], min_recall: float = 0.85) -> Dict[str, Any]:
    """
    Selects operating threshold based on clinical safety decision objective:
    1. Filter for candidates achieving Recall >= min_recall (minimizing dangerous false negatives).
    2. Among those, select threshold maximizing F0.5 (reducing clinician alert fatigue).
    3. If no threshold meets min_recall, select threshold with highest F1.
    """
    eligible = [row for row in threshold_table if row["recall"] >= min_recall]
    if eligible:
        # Maximize F0.5 to balance precision while guaranteeing sensitivity
        best = max(eligible, key=lambda r: (r["f0.5"], r["f1"], -r["false_negative_rate"]))
        selection_reason = f"Safety Objective: Guaranteed Recall >= {min_recall:.2f} while maximizing F0.5 ({best['f0.5']:.4f}) to limit alert fatigue."
    else:
        best = max(threshold_table, key=lambda r: (r["f1"], r["recall"]))
        selection_reason = f"Fallback Objective: Maximized F1 ({best['f1']:.4f}) and Recall ({best['recall']:.4f})."

    return {
        "selected_threshold": best["threshold"],
        "metrics": best,
        "selection_reason": selection_reason
    }


def run_threshold_analysis():
    print("=" * 80)
    print("MediSafe AI — Phase 3.3 Operating Threshold Analysis")
    print("=" * 80)

    if not VAL_PREDS_DIR.exists():
        raise FileNotFoundError(f"Missing validation predictions directory: {VAL_PREDS_DIR}. Run train_phase3.py first.")

    y_val_1to1 = load_val_labels(FEAT_1TO1_FILE)
    y_val_1to2 = load_val_labels(FEAT_1TO2_FILE)

    benchmarks = {
        "full_1to1": {"y_val": y_val_1to1, "models": ["logistic_regression", "random_forest", "gradient_boosting"]},
        "full_1to2": {"y_val": y_val_1to2, "models": ["logistic_regression", "random_forest", "gradient_boosting"]}
    }

    full_results = {}

    for b_name, b_info in benchmarks.items():
        print(f"\n--- Benchmark: {b_name} (Val N={len(b_info['y_val']):,}) ---")
        full_results[b_name] = {}

        for m_name in b_info["models"]:
            prob_file = VAL_PREDS_DIR / f"{b_name}_{m_name}_val_probs.npy"
            if not prob_file.exists():
                print(f"  [SKIP] Missing probabilities file: {prob_file.name}")
                continue

            y_prob = np.load(prob_file)
            table = evaluate_threshold_sweep(b_info["y_val"], y_prob, m_name, b_name)
            selection = select_safety_optimal_threshold(table, min_recall=0.85)

            print(f"\nModel: {m_name.upper()} ({b_name})")
            print(f"{'Thresh':<7} | {'Prec':<7} | {'Recall':<7} | {'F1':<7} | {'F0.5':<7} | {'Spec':<7} | {'FPR':<7} | {'FNR':<7} | {'TP':<6} | {'FN':<6}")
            print("-" * 80)
            for row in table:
                sel_marker = " <-- SELECTED" if row["threshold"] == selection["selected_threshold"] else ""
                print(f"{row['threshold']:<7.2f} | {row['precision']:<7.4f} | {row['recall']:<7.4f} | {row['f1']:<7.4f} | {row['f0.5']:<7.4f} | {row['specificity']:<7.4f} | {row['false_positive_rate']:<7.4f} | {row['false_negative_rate']:<7.4f} | {row['tp']:<6} | {row['fn']:<6}{sel_marker}")

            print(f"  >> Selected Threshold: {selection['selected_threshold']} ({selection['selection_reason']})")

            full_results[b_name][m_name] = {
                "threshold_table": table,
                "selection": selection
            }

    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(full_results, f, indent=2)

    print(f"\n✅ Threshold analysis saved -> {OUT_FILE}")


if __name__ == "__main__":
    run_threshold_analysis()
