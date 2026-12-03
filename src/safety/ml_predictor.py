"""
MediSafe AI — ML Interaction Inference Engine
Module: src/safety/ml_predictor.py

Loads and executes the Phase 3 Champion model:
HistGradientBoostingClassifier on benchmark full_1to2 (seed=42).

Strict Execution Protocol:
1. Ingests normalized drug pairs (da < db).
2. Generates exactly the 23 features in exact schema order.
3. Obtains training graph degrees strictly from the Phase 3 training fold.
4. Generates calibrated model probability.
5. Returns comprehensive ML metadata (model version, schema version, operating threshold 0.20, tier-1 threshold 0.50).
6. Fails safely on missing artifacts, feature dimension mismatch, or invalid inputs.
"""

import csv
import json
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple, Any

import joblib
import numpy as np

from src.safety.schemas import (
    MLPrediction,
    NormalizedDrug
)

EXPECTED_FEATURE_COUNT = 23


def compute_jaccard(sa: Set[str], sb: Set[str]) -> float:
    """Compute Jaccard similarity between two string sets."""
    if not sa or not sb:
        return 0.0
    union = sa | sb
    if not union:
        return 0.0
    return round(len(sa & sb) / len(union), 4)


def compute_max_prefix(codes_a: List[str], codes_b: List[str]) -> int:
    """Compute maximum character prefix match between two ATC code lists."""
    if not codes_a or not codes_b:
        return 0
    max_d = 0
    for ca in codes_a:
        for cb in codes_b:
            d = 0
            for a, b in zip(ca, cb):
                if a == b:
                    d += 1
                else:
                    break
            if d > max_d:
                max_d = d
    return max_d


class MLPredictor:
    """
    Inference wrapper for Phase 3 HistGradientBoosting champion model.
    """

    def __init__(
        self,
        model_dir: Optional[Path] = None,
        features_csv_path: Optional[Path] = None,
        degrees_cache_path: Optional[Path] = None
    ):
        workspace_root = Path(__file__).resolve().parent.parent.parent
        if model_dir is None:
            model_dir = workspace_root / "models" / "phase3" / "full_1to2" / "gradient_boosting"
        if features_csv_path is None:
            features_csv_path = workspace_root / "data" / "processed" / "ddi_ml_features_full_1to2.csv"
        if degrees_cache_path is None:
            degrees_cache_path = workspace_root / "data" / "metadata" / "phase3_train_degrees.json"

        self.model_dir = Path(model_dir)
        self.features_csv_path = Path(features_csv_path)
        self.degrees_cache_path = Path(degrees_cache_path)

        self.model_path = self.model_dir / "model.joblib"
        self.features_json_path = self.model_dir / "features.json"

        self.model = None
        self.feature_names: List[str] = []
        self.train_degrees: Dict[str, int] = {}

        self._load_artifacts()

    def _load_artifacts(self) -> None:
        """Load champion model, feature catalog, and training graph degree lookup."""
        # 1. Model verification & load
        if not self.model_path.exists():
            raise FileNotFoundError(f"Champion model artifact missing at {self.model_path}")
        self.model = joblib.load(self.model_path)

        # 2. Features JSON verification
        if not self.features_json_path.exists():
            raise FileNotFoundError(f"Feature specification missing at {self.features_json_path}")
        with open(self.features_json_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
            self.feature_names = meta.get("features", [])

        if len(self.feature_names) != EXPECTED_FEATURE_COUNT:
            raise ValueError(
                f"Feature schema mismatch: Expected {EXPECTED_FEATURE_COUNT} features, found {len(self.feature_names)}"
            )

        # 3. Load or build train_degrees cache
        self._load_or_build_train_degrees()

    def _load_or_build_train_degrees(self) -> None:
        """Load cached training degrees or construct them from ddi_ml_features_full_1to2.csv."""
        if self.degrees_cache_path.exists():
            try:
                with open(self.degrees_cache_path, "r", encoding="utf-8") as f:
                    self.train_degrees = json.load(f)
                return
            except Exception:
                pass  # Rebuild if corrupted

        if not self.features_csv_path.exists():
            raise FileNotFoundError(
                f"Required features matrix missing at {self.features_csv_path} to build degree index."
            )

        deg_map: Dict[str, int] = {}
        with open(self.features_csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                if r.get("split") == "train":
                    da = r.get("drug_a_canonical", "")
                    db = r.get("drug_b_canonical", "")
                    deg_a = int(r.get("train_degree_drug_a", 0) or 0)
                    deg_b = int(r.get("train_degree_drug_b", 0) or 0)
                    if da and da not in deg_map:
                        deg_map[da] = deg_a
                    if db and db not in deg_map:
                        deg_map[db] = deg_b

        self.train_degrees = deg_map

        # Save cache for instant subsequent startup
        self.degrees_cache_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.degrees_cache_path, "w", encoding="utf-8") as f:
            json.dump(self.train_degrees, f)

    def extract_features(
        self,
        drug_a: NormalizedDrug,
        drug_b: NormalizedDrug
    ) -> Dict[str, float]:
        """
        Generate exact 23 predictor features for canonical pair (drug_a < drug_b).
        """
        da = drug_a.canonical_name
        db = drug_b.canonical_name

        if da >= db:
            raise ValueError(
                f"Canonical ordering violation in feature extractor: '{da}' >= '{db}'"
            )

        cid_a = drug_a.pubchem_cid or ""
        cid_b = drug_b.pubchem_cid or ""

        codes_a = drug_a.atc_codes
        codes_b = drug_b.atc_codes

        l1_a = {x[:1] for x in codes_a if len(x) >= 1}
        l1_b = {x[:1] for x in codes_b if len(x) >= 1}
        l2_a = {x[:3] for x in codes_a if len(x) >= 3}
        l2_b = {x[:3] for x in codes_b if len(x) >= 3}
        l3_a = {x[:4] for x in codes_a if len(x) >= 4}
        l3_b = {x[:4] for x in codes_b if len(x) >= 4}
        l4_a = {x[:5] for x in codes_a if len(x) >= 5}
        l4_b = {x[:5] for x in codes_b if len(x) >= 5}

        all_l1 = l1_a | l1_b

        deg_a = self.train_degrees.get(da, 0)
        deg_b = self.train_degrees.get(db, 0)

        feat_dict: Dict[str, float] = {
            "has_cid_a": float(int(bool(cid_a))),
            "has_cid_b": float(int(bool(cid_b))),
            "both_have_cid": float(int(bool(cid_a and cid_b))),
            "num_atc_a": float(len(codes_a)),
            "num_atc_b": float(len(codes_b)),
            "atc_missing_flag": float(int(len(codes_a) == 0 or len(codes_b) == 0)),
            "same_atc_l1": float(int(bool(l1_a & l1_b))),
            "same_atc_l2": float(int(bool(l2_a & l2_b))),
            "same_atc_l3": float(int(bool(l3_a & l3_b))),
            "same_atc_l4": float(int(bool(l4_a & l4_b))),
            "atc_l1_jaccard": float(compute_jaccard(l1_a, l1_b)),
            "atc_l2_jaccard": float(compute_jaccard(l2_a, l2_b)),
            "atc_l3_jaccard": float(compute_jaccard(l3_a, l3_b)),
            "atc_l4_jaccard": float(compute_jaccard(l4_a, l4_b)),
            "max_atc_prefix_depth": float(compute_max_prefix(codes_a, codes_b)),
            "is_c_cardiovascular": float(int("C" in all_l1)),
            "is_n_nervous": float(int("N" in all_l1)),
            "is_b_blood": float(int("B" in all_l1)),
            "is_j_antiinfective": float(int("J" in all_l1)),
            "train_degree_drug_a": float(deg_a),
            "train_degree_drug_b": float(deg_b),
            "train_degree_sum": float(deg_a + deg_b),
            "train_degree_diff": float(abs(deg_a - deg_b)),
        }

        # Validate that all expected features are present
        for f in self.feature_names:
            if f not in feat_dict:
                raise KeyError(f"Critical feature generation failure: '{f}' missing from vector.")

        return feat_dict

    def predict_pair(
        self,
        drug_a: NormalizedDrug,
        drug_b: NormalizedDrug
    ) -> MLPrediction:
        """
        Predict interaction probability for normalized pair using champion HistGradientBoosting model.
        """
        da = drug_a.canonical_name
        db = drug_b.canonical_name
        pid = f"{da}||{db}"

        feat_dict = self.extract_features(drug_a, drug_b)

        # Assemble strictly ordered array
        x_vector = np.array([[feat_dict[fname] for fname in self.feature_names]], dtype=np.float32)

        # Predict probability of interaction (Class 1)
        prob = float(self.model.predict_proba(x_vector)[0, 1])
        operating_threshold = 0.20
        tier_1_threshold = 0.50
        predicted_label = 1 if prob >= operating_threshold else 0

        return MLPrediction(
            pair_id=pid,
            model_probability=round(prob, 4),
            predicted_label=predicted_label,
            operating_threshold=operating_threshold,
            tier_1_threshold=tier_1_threshold,
            model_version="phase3_hist_gradient_boosting_full_1to2_v1",
            feature_schema_version="23_features_v1",
            features_vector=feat_dict
        )
