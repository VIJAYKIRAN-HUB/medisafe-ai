#!/usr/bin/env python3
"""
MediSafe AI — Phase 3.1 & 3.2: Baseline Model Training Suite & Metrics
Script: src/models/train_phase3.py

Trains reproducible baseline models:
1. Logistic Regression (Linear baseline with StandardScaler)
2. Random Forest (Bagging non-linear ensemble)
3. HistGradientBoosting (Gradient boosting non-linear ensemble)
4. XGBoost (if available in environment)

Strict Protocol:
- Train ONLY on training split (split == 'train')
- Keep validation split for threshold/model tuning (split == 'val')
- Keep test split UNTOUCHED (split == 'test')
- Save all artifacts to models/phase3/
"""

import os
import csv
import json
import math
import shutil
from pathlib import Path
from typing import Dict, List, Set, Tuple, Any, Optional

try:
    import joblib
except ImportError:
    import pickle as joblib

import numpy as np

# Scikit-learn imports
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score, fbeta_score,
    roc_auc_score, average_precision_score, confusion_matrix
)

# Optional XGBoost
HAS_XGBOOST = False
try:
    import xgboost as xgb
    HAS_XGBOOST = True
except ImportError:
    HAS_XGBOOST = False

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
PROCESSED_DIR = WORKSPACE_ROOT / "data" / "processed"
MODELS_DIR = WORKSPACE_ROOT / "models" / "phase3"
METADATA_DIR = WORKSPACE_ROOT / "data" / "metadata"

FEAT_1TO1_FILE = PROCESSED_DIR / "ddi_ml_features_full_1to1.csv"
FEAT_1TO2_FILE = PROCESSED_DIR / "ddi_ml_features_full_1to2.csv"

PREDICTOR_FEATURES = [
    "has_cid_a", "has_cid_b", "both_have_cid",
    "num_atc_a", "num_atc_b", "atc_missing_flag",
    "same_atc_l1", "same_atc_l2", "same_atc_l3", "same_atc_l4",
    "atc_l1_jaccard", "atc_l2_jaccard", "atc_l3_jaccard", "atc_l4_jaccard",
    "max_atc_prefix_depth",
    "is_c_cardiovascular", "is_n_nervous", "is_b_blood", "is_j_antiinfective",
    "train_degree_drug_a", "train_degree_drug_b", "train_degree_sum", "train_degree_diff"
]

RANDOM_SEED = 42


def load_dataset_splits(feat_file: Path) -> Tuple[Dict[str, np.ndarray], Dict[str, np.ndarray], Dict[str, List[Dict[str, Any]]]]:
    """Loads dataset and partitions strictly into train, val, test."""
    print(f"Loading features from {feat_file.name}...")
    X_dict = {"train": [], "val": [], "test": []}
    y_dict = {"train": [], "val": [], "test": []}
    meta_dict = {"train": [], "val": [], "test": []}

    with open(feat_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            split = r["split"]
            if split not in X_dict:
                continue

            feats = [float(r[col]) for col in PREDICTOR_FEATURES]
            label = int(r["label"])

            X_dict[split].append(feats)
            y_dict[split].append(label)
            meta_dict[split].append({
                "pair_id": r["pair_id"],
                "drug_a_canonical": r["drug_a_canonical"],
                "drug_b_canonical": r["drug_b_canonical"],
                "cold_start_split": r.get("cold_start_split", "train"),
                "label": label,
                "label_source": r.get("label_source", "")
            })

    X_arrays = {k: np.array(v, dtype=np.float32) for k, v in X_dict.items()}
    y_arrays = {k: np.array(v, dtype=np.int32) for k, v in y_dict.items()}

    print(f"  Train: X={X_arrays['train'].shape}, y={y_arrays['train'].shape} (pos={np.sum(y_arrays['train'] == 1):,}, neg={np.sum(y_arrays['train'] == 0):,})")
    print(f"  Val:   X={X_arrays['val'].shape}, y={y_arrays['val'].shape} (pos={np.sum(y_arrays['val'] == 1):,}, neg={np.sum(y_arrays['val'] == 0):,})")
    print(f"  Test:  X={X_arrays['test'].shape}, y={y_arrays['test'].shape} (pos={np.sum(y_arrays['test'] == 1):,}, neg={np.sum(y_arrays['test'] == 0):,})")

    return X_arrays, y_arrays, meta_dict


def compute_comprehensive_metrics(y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5) -> Dict[str, Any]:
    """Computes full suite of healthcare safety decision metrics."""
    y_pred = (y_prob >= threshold).astype(int)

    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    acc = accuracy_score(y_true, y_pred)
    prec = precision_score(y_true, y_pred, zero_division=0)
    rec = recall_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    f05 = fbeta_score(y_true, y_pred, beta=0.5, zero_division=0)

    try:
        roc_auc = roc_auc_score(y_true, y_prob)
    except Exception:
        roc_auc = 0.0

    try:
        pr_auc = average_precision_score(y_true, y_prob)
    except Exception:
        pr_auc = 0.0

    specificity = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    fnr = fn / (fn + tp) if (fn + tp) > 0 else 0.0

    return {
        "threshold": round(threshold, 4),
        "accuracy": round(float(acc), 4),
        "precision": round(float(prec), 4),
        "recall": round(float(rec), 4),
        "f1": round(float(f1), 4),
        "f0.5": round(float(f05), 4),
        "roc_auc": round(float(roc_auc), 4),
        "pr_auc": round(float(pr_auc), 4),
        "specificity": round(float(specificity), 4),
        "false_positive_rate": round(float(fpr), 4),
        "false_negative_rate": round(float(fnr), 4),
        "tp": int(tp),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "total": int(len(y_true))
    }


def train_baseline_suite(benchmark_name: str, feat_file: Path) -> Dict[str, Any]:
    print("\n" + "=" * 80)
    print(f"Training Baseline Model Suite on Benchmark: {benchmark_name}")
    print("=" * 80)

    benchmark_dir = MODELS_DIR / benchmark_name
    benchmark_dir.mkdir(parents=True, exist_ok=True)

    X, y, meta = load_dataset_splits(feat_file)

    # 1. Feature Preprocessing (fit STRICTLY on train)
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X["train"])
    X_val_scaled = scaler.transform(X["val"])

    # Define model suite
    models = {}

    # Model A: Logistic Regression
    lr = LogisticRegression(
        C=1.0,
        max_iter=1000,
        random_state=RANDOM_SEED,
        class_weight="balanced" if "1to2" in benchmark_name else None
    )
    models["logistic_regression"] = {"model": lr, "scaled": True}

    # Model B: Random Forest
    rf = RandomForestClassifier(
        n_estimators=100,
        max_depth=12,
        min_samples_split=10,
        min_samples_leaf=5,
        random_state=RANDOM_SEED,
        n_jobs=-1,
        class_weight="balanced" if "1to2" in benchmark_name else None
    )
    models["random_forest"] = {"model": rf, "scaled": False}

    # Model C: HistGradientBoosting
    hgb = HistGradientBoostingClassifier(
        max_iter=100,
        max_depth=8,
        min_samples_leaf=20,
        learning_rate=0.08,
        random_state=RANDOM_SEED
    )
    models["gradient_boosting"] = {"model": hgb, "scaled": False}

    # Model D: XGBoost (if available)
    if HAS_XGBOOST:
        scale_pos_weight = 2.0 if "1to2" in benchmark_name else 1.0
        xgb_clf = xgb.XGBClassifier(
            n_estimators=100,
            max_depth=6,
            learning_rate=0.08,
            random_state=RANDOM_SEED,
            scale_pos_weight=scale_pos_weight,
            eval_metric="logloss"
        )
        models["xgboost"] = {"model": xgb_clf, "scaled": False}

    benchmark_results = {}

    for name, item in models.items():
        print(f"\nTraining [{name}]...")
        clf = item["model"]
        scaled = item["scaled"]

        X_tr = X_train_scaled if scaled else X["train"]
        X_v = X_val_scaled if scaled else X["val"]

        clf.fit(X_tr, y["train"])

        # Predict validation probabilities
        val_probs = clf.predict_proba(X_v)[:, 1]
        metrics_val_05 = compute_comprehensive_metrics(y["val"], val_probs, threshold=0.5)

        print(f"  [VAL @ 0.50] Acc: {metrics_val_05['accuracy']} | Rec: {metrics_val_05['recall']} | Prec: {metrics_val_05['precision']} | F1: {metrics_val_05['f1']} | PR-AUC: {metrics_val_05['pr_auc']}")

        # Save artifacts
        model_save_dir = benchmark_dir / name
        model_save_dir.mkdir(parents=True, exist_ok=True)

        joblib.dump(clf, model_save_dir / "model.joblib")
        if scaled:
            joblib.dump(scaler, model_save_dir / "preprocessor.joblib")
        else:
            joblib.dump(None, model_save_dir / "preprocessor.joblib")

        with open(model_save_dir / "features.json", "w", encoding="utf-8") as f:
            json.dump({
                "features": PREDICTOR_FEATURES,
                "count": len(PREDICTOR_FEATURES),
                "is_scaled": scaled,
                "benchmark": benchmark_name
            }, f, indent=2)

        benchmark_results[name] = {
            "metrics_val_default": metrics_val_05,
            "val_probabilities": val_probs.tolist(),
            "model_path": str(model_save_dir / "model.joblib"),
            "preprocessor_path": str(model_save_dir / "preprocessor.joblib"),
            "is_scaled": scaled
        }

    return {
        "benchmark": benchmark_name,
        "results": benchmark_results,
        "X": X,
        "y": y,
        "meta": meta,
        "scaler": scaler
    }


def run_training_pipeline():
    print("=" * 80)
    print("MediSafe AI — Phase 3.1 Baseline Model Suite Training Pipeline")
    print("=" * 80)

    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    results_1to1 = train_baseline_suite("full_1to1", FEAT_1TO1_FILE)
    results_1to2 = train_baseline_suite("full_1to2", FEAT_1TO2_FILE)

    # Save validation predictions for threshold analysis
    val_preds_dir = METADATA_DIR / "phase3_val_predictions"
    val_preds_dir.mkdir(parents=True, exist_ok=True)

    for b_name, b_res in [("full_1to1", results_1to1), ("full_1to2", results_1to2)]:
        summary_out = {}
        for m_name, m_data in b_res["results"].items():
            summary_out[m_name] = {
                "metrics_val_default": m_data["metrics_val_default"],
                "model_path": m_data["model_path"],
                "is_scaled": m_data["is_scaled"]
            }
            # Save raw validation probability array
            np.save(val_preds_dir / f"{b_name}_{m_name}_val_probs.npy", np.array(m_data["val_probabilities"]))

        with open(val_preds_dir / f"{b_name}_val_summary.json", "w", encoding="utf-8") as f:
            json.dump(summary_out, f, indent=2)

    print("\n✅ All baseline models trained and saved to models/phase3/")


if __name__ == "__main__":
    run_training_pipeline()
