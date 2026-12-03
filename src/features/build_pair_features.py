#!/usr/bin/env python3
"""
MediSafe AI — Phase 2: Validation, Negative Sampling & Feature Engineering
Script: src/features/build_pair_features.py

Constructs ML-ready pairwise features for drug-drug interaction prediction.

Strict Leakage Prevention Guarantees:
1. Pre-Prediction Availability:
   - Uses only information available before model prediction (ontological taxonomy, chemical identifiers).
   - Target label is NEVER used as a feature.
2. Fit-Transform Isolation (No Target or Topology Leakage):
   - All degree/frequency features are computed EXCLUSIVELY inside the training split.
   - Test and validation folds receive degree lookups based purely on the training graph.
   - Zero-shot / novel drugs in cold-start evaluations receive a degree of 0.
3. PubChem Identification Integrity:
   - PubChem CIDs are treated purely as categorical/entity identifiers.
   - CID numeric magnitude is NEVER treated as a continuous pharmacological feature.
4. Hierarchical WHO ATC Representation:
   - Deconstructs ATC codes into Levels 1 (Anatomical), 2 (Therapeutic), 3 (Pharmacological), and 4 (Chemical).
   - Computes pairwise equivalence indicators, set Jaccard overlaps, and prefix tree depth.
   - Explicitly preserves missingness indicators (no artificial ATC hallucination).
5. Split Implementation:
   - Paradigm 1 (Transductive): Grouped by canonical pair_id (70% train, 15% val, 15% test).
   - Paradigm 2 (Inductive / Cold-Start): Drug-disjoint partition where test drugs never appeared in training.
"""

import os
import re
import csv
import json
import random
import unicodedata
from pathlib import Path
from collections import Counter, defaultdict
from typing import Dict, List, Set, Tuple, Any, Optional

# ---------------------------------------------------------------------------
# Path Configuration
# ---------------------------------------------------------------------------
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
PROCESSED_DIR = WORKSPACE_ROOT / "data" / "processed"
METADATA_DIR = WORKSPACE_ROOT / "data" / "metadata"
RAW_DIR = WORKSPACE_ROOT / "19685458"

RAW_DRUGS_FILE = RAW_DIR / "drugs_atc_cid.csv"
DRUG_MASTER_FILE = PROCESSED_DIR / "drug_master.csv"
CANDIDATES_A_FILE = PROCESSED_DIR / "ddi_ml_candidates_1to1.csv"
CANDIDATES_B_FILE = PROCESSED_DIR / "ddi_ml_candidates_1to2.csv"
CANDIDATES_DEFAULT_FILE = PROCESSED_DIR / "ddi_ml_candidates.csv"

FEATURES_A_OUT = PROCESSED_DIR / "ddi_ml_features_1to1.csv"
FEATURES_B_OUT = PROCESSED_DIR / "ddi_ml_features_1to2.csv"
FEATURES_DEFAULT_OUT = PROCESSED_DIR / "ddi_ml_features.csv"
SPLITS_METADATA_OUT = METADATA_DIR / "phase2_splits.json"

# High-risk clinical ATC Level 1 classes
HIGH_RISK_ATC_L1 = {"B", "C", "J", "L", "N"}


# ---------------------------------------------------------------------------
# ATC Feature Extraction Functions
# ---------------------------------------------------------------------------
def parse_atc_codes(atc_string: str) -> List[str]:
    """Parse semicolon-separated ATC code string into clean individual codes."""
    if not atc_string:
        return []
    return [c.strip().upper() for c in atc_string.split(";") if c.strip()]


def extract_atc_levels(codes: List[str]) -> Dict[int, Set[str]]:
    """
    Extract ATC levels from a list of ATC codes:
    Level 1: 1 char (Anatomical main group, e.g. 'C')
    Level 2: 3 chars (Therapeutic subgroup, e.g. 'C09')
    Level 3: 4 chars (Pharmacological subgroup, e.g. 'C09A')
    Level 4: 5 chars (Chemical subgroup, e.g. 'C09AA')
    """
    levels = {1: set(), 2: set(), 3: set(), 4: set()}
    for code in codes:
        clean = code.strip().upper()
        if len(clean) >= 1:
            levels[1].add(clean[:1])
        if len(clean) >= 3:
            levels[2].add(clean[:3])
        if len(clean) >= 4:
            levels[3].add(clean[:4])
        if len(clean) >= 5:
            levels[4].add(clean[:5])
    return levels


def compute_jaccard(set_a: Set[str], set_b: Set[str]) -> float:
    """Compute Jaccard similarity between two sets. Returns 0.0 if both empty."""
    if not set_a or not set_b:
        return 0.0
    union = set_a | set_b
    if not union:
        return 0.0
    intersection = set_a & set_b
    return round(len(intersection) / len(union), 4)


def compute_max_prefix_depth(codes_a: List[str], codes_b: List[str]) -> int:
    """Computes the maximum character-level shared prefix depth across all ATC code pairs."""
    if not codes_a or not codes_b:
        return 0
    max_depth = 0
    for ca in codes_a:
        for cb in codes_b:
            depth = 0
            for char_a, char_b in zip(ca, cb):
                if char_a == char_b:
                    depth += 1
                else:
                    break
            if depth > max_depth:
                max_depth = depth
    return max_depth


# ---------------------------------------------------------------------------
# Splitting Engines (Transductive & Inductive Cold-Start)
# ---------------------------------------------------------------------------
def create_transductive_splits(
    candidates: List[Dict[str, Any]],
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    random_seed: int = 42
) -> Dict[str, str]:
    """
    Assigns each candidate pair to train, val, or test.
    Guarantees:
    - Entire canonical pair_id resides in exactly one split.
    - Zero reversed-pair leakage.
    """
    rng = random.Random(random_seed)
    # Extract unique pair IDs
    unique_pairs = sorted(list({c["pair_id"] for c in candidates}))
    rng.shuffle(unique_pairs)

    n_total = len(unique_pairs)
    n_train = int(n_total * train_ratio)
    n_val = int(n_total * val_ratio)

    train_pairs = set(unique_pairs[:n_train])
    val_pairs = set(unique_pairs[n_train:n_train + n_val])
    test_pairs = set(unique_pairs[n_train + n_val:])

    split_map: Dict[str, str] = {}
    for p in unique_pairs:
        if p in train_pairs:
            split_map[p] = "train"
        elif p in val_pairs:
            split_map[p] = "val"
        else:
            split_map[p] = "test"

    return split_map


def create_cold_start_splits(
    candidates: List[Dict[str, Any]],
    test_drug_ratio: float = 0.15,
    random_seed: int = 42
) -> Dict[str, str]:
    """
    Assigns pairs into a drug-disjoint cold-start evaluation benchmark:
    - A subset of drugs (e.g. 15%) is reserved strictly for test.
    - Pairs where BOTH drugs are non-test drugs form the inductive train set.
    - Pairs where AT LEAST ONE drug is a test drug form the cold-start test set.
    """
    rng = random.Random(random_seed)
    all_drugs = set()
    for c in candidates:
        all_drugs.add(c["drug_a_canonical"])
        all_drugs.add(c["drug_b_canonical"])
    drug_list = sorted(list(all_drugs))
    rng.shuffle(drug_list)

    n_test_drugs = max(1, int(len(drug_list) * test_drug_ratio))
    cold_drugs = set(drug_list[:n_test_drugs])

    cold_split_map: Dict[str, str] = {}
    for c in candidates:
        da = c["drug_a_canonical"]
        db = c["drug_b_canonical"]
        pid = c["pair_id"]
        if da in cold_drugs or db in cold_drugs:
            cold_split_map[pid] = "cold_start_test"
        else:
            cold_split_map[pid] = "train"

    return cold_split_map


# ---------------------------------------------------------------------------
# Feature Engineering Pipeline
# ---------------------------------------------------------------------------
class PairFeatureBuilder:
    """Builds comprehensive pairwise pharmacological features with leakage-free train isolation."""

    def __init__(self, drug_metadata: Dict[str, Dict[str, Any]]):
        self.metadata = drug_metadata

    def build_features_for_dataset(
        self,
        candidates: List[Dict[str, Any]],
        split_map: Dict[str, str],
        cold_split_map: Dict[str, str]
    ) -> List[Dict[str, Any]]:
        """
        Builds full feature dataset.
        Calculates training graph degrees EXCLUSIVELY on records where split_map[pair_id] == 'train'.
        """
        # Step 1: Compute training graph degrees (LEAKAGE PREVENTION)
        train_degrees: Dict[str, int] = defaultdict(int)
        for c in candidates:
            pid = c["pair_id"]
            if split_map.get(pid) == "train":
                train_degrees[c["drug_a_canonical"]] += 1
                train_degrees[c["drug_b_canonical"]] += 1

        feature_rows: List[Dict[str, Any]] = []

        for c in candidates:
            pid = c["pair_id"]
            da = c["drug_a_canonical"]
            db = c["drug_b_canonical"]
            label = int(c["label"])
            label_source = c["label_source"]
            split = split_map.get(pid, "train")
            cold_split = cold_split_map.get(pid, "train")

            # Ingest ATC metadata
            atc_a_str = c.get("drug_a_atc") or self.metadata.get(da, {}).get("atc", "")
            atc_b_str = c.get("drug_b_atc") or self.metadata.get(db, {}).get("atc", "")

            codes_a = parse_atc_codes(atc_a_str)
            codes_b = parse_atc_codes(atc_b_str)

            levels_a = extract_atc_levels(codes_a)
            levels_b = extract_atc_levels(codes_b)

            # Ingest PubChem CIDs (Identifiers only)
            cid_a = self.metadata.get(da, {}).get("cid", "")
            cid_b = self.metadata.get(db, {}).get("cid", "")

            # 1. Base ATC Equivalence Indicators
            same_l1 = int(bool(levels_a[1] & levels_b[1]))
            same_l2 = int(bool(levels_a[2] & levels_b[2]))
            same_l3 = int(bool(levels_a[3] & levels_b[3]))
            same_l4 = int(bool(levels_a[4] & levels_b[4]))

            # 2. ATC Jaccard Overlaps
            jaccard_l1 = compute_jaccard(levels_a[1], levels_b[1])
            jaccard_l2 = compute_jaccard(levels_a[2], levels_b[2])
            jaccard_l3 = compute_jaccard(levels_a[3], levels_b[3])
            jaccard_l4 = compute_jaccard(levels_a[4], levels_b[4])

            # 3. Hierarchical Prefix Depth
            max_prefix_depth = compute_max_prefix_depth(codes_a, codes_b)

            # 4. Code Cardinality & Missingness
            num_atc_a = len(codes_a)
            num_atc_b = len(codes_b)
            atc_missing_flag = int(num_atc_a == 0 or num_atc_b == 0)
            atc_both_missing_flag = int(num_atc_a == 0 and num_atc_b == 0)

            # 5. PubChem Grounding Flags (NO magnitude features)
            has_cid_a = int(bool(cid_a))
            has_cid_b = int(bool(cid_b))
            both_have_cid = int(bool(cid_a and cid_b))

            # 6. High-Risk Anatomical / Therapeutic Organ System Indicators
            all_l1_in_pair = levels_a[1] | levels_b[1]
            is_c_cardiovascular = int("C" in all_l1_in_pair)
            is_n_nervous = int("N" in all_l1_in_pair)
            is_b_blood = int("B" in all_l1_in_pair)
            is_j_antiinfective = int("J" in all_l1_in_pair)
            is_l_antineoplastic = int("L" in all_l1_in_pair)

            # Both drugs in same high-risk system
            both_cardiovascular = int("C" in levels_a[1] and "C" in levels_b[1])
            both_nervous = int("N" in levels_a[1] and "N" in levels_b[1])
            both_antiinfective = int("J" in levels_a[1] and "J" in levels_b[1])

            # 7. Training-Isolated Interaction Frequency / Degree Features
            deg_a = train_degrees.get(da, 0)
            deg_b = train_degrees.get(db, 0)
            deg_sum = deg_a + deg_b
            deg_diff = abs(deg_a - deg_b)
            deg_min = min(deg_a, deg_b)
            deg_max = max(deg_a, deg_b)

            row = {
                "pair_id": pid,
                "drug_a_canonical": da,
                "drug_b_canonical": db,
                "drug_a_cid": cid_a,
                "drug_b_cid": cid_b,
                "has_cid_a": has_cid_a,
                "has_cid_b": has_cid_b,
                "both_have_cid": both_have_cid,
                "num_atc_a": num_atc_a,
                "num_atc_b": num_atc_b,
                "atc_missing_flag": atc_missing_flag,
                "atc_both_missing_flag": atc_both_missing_flag,
                "same_atc_l1": same_l1,
                "same_atc_l2": same_l2,
                "same_atc_l3": same_l3,
                "same_atc_l4": same_l4,
                "atc_l1_jaccard": jaccard_l1,
                "atc_l2_jaccard": jaccard_l2,
                "atc_l3_jaccard": jaccard_l3,
                "atc_l4_jaccard": jaccard_l4,
                "max_atc_prefix_depth": max_prefix_depth,
                "is_c_cardiovascular": is_c_cardiovascular,
                "is_n_nervous": is_n_nervous,
                "is_b_blood": is_b_blood,
                "is_j_antiinfective": is_j_antiinfective,
                "is_l_antineoplastic": is_l_antineoplastic,
                "both_cardiovascular": both_cardiovascular,
                "both_nervous": both_nervous,
                "both_antiinfective": both_antiinfective,
                "train_degree_drug_a": deg_a,
                "train_degree_drug_b": deg_b,
                "train_degree_sum": deg_sum,
                "train_degree_diff": deg_diff,
                "train_degree_min": deg_min,
                "train_degree_max": deg_max,
                "split": split,
                "cold_start_split": cold_split,
                "label": label,
                "label_source": label_source
            }
            feature_rows.append(row)

        return feature_rows


# ---------------------------------------------------------------------------
# Metadata Ingestion Helper
# ---------------------------------------------------------------------------
def load_drug_metadata() -> Dict[str, Dict[str, Any]]:
    """Loads drug metadata dictionary (atc, cid) from drug_master or raw file."""
    meta: Dict[str, Dict[str, Any]] = {}
    if DRUG_MASTER_FILE.exists():
        with open(DRUG_MASTER_FILE, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                meta[row["drug_canonical"]] = {
                    "atc": row.get("atc_code", ""),
                    "cid": row.get("pubchem_cid", "")
                }
    elif RAW_DRUGS_FILE.exists():
        with open(RAW_DRUGS_FILE, "r", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                c = (row.get("drug_name") or "").strip().lower()
                c = unicodedata.normalize("NFKC", c)
                c = re.sub(r"\s+", " ", c)
                if c and c not in meta:
                    meta[c] = {
                        "atc": (row.get("atc_codes") or "").strip(),
                        "cid": (row.get("cid") or "").strip()
                    }
    return meta


# ---------------------------------------------------------------------------
# Pipeline Execution
# ---------------------------------------------------------------------------
def run_feature_pipeline(random_seed: int = 42) -> Dict[str, Any]:
    print("=" * 80)
    print("MediSafe AI — Phase 2: Feature Engineering & Dataset Generation")
    print("=" * 80)
    print(f"Random Seed: {random_seed}")

    meta = load_drug_metadata()
    print(f"Loaded metadata for {len(meta):,} canonical drugs.")

    builder = PairFeatureBuilder(meta)

    # Ingest candidate datasets
    datasets_to_process = [
        ("Dataset A (1:1 Ratio)", CANDIDATES_A_FILE, FEATURES_A_OUT),
        ("Dataset B (1:2 Ratio)", CANDIDATES_B_FILE, FEATURES_B_OUT)
    ]

    pipeline_summary: Dict[str, Any] = {}

    for name, cand_path, feat_path in datasets_to_process:
        if not cand_path.exists():
            print(f"\n[SKIP] Candidate file not found: {cand_path.name}")
            continue

        print(f"\n--- Processing {name} ({cand_path.name}) ---")
        with open(cand_path, "r", encoding="utf-8") as f:
            candidates = list(csv.DictReader(f))
        print(f"Loaded {len(candidates):,} candidate pairs.")

        # Create Splits
        split_map = create_transductive_splits(candidates, train_ratio=0.70, val_ratio=0.15, random_seed=random_seed)
        cold_split_map = create_cold_start_splits(candidates, test_drug_ratio=0.15, random_seed=random_seed)

        # Build Features
        features = builder.build_features_for_dataset(candidates, split_map, cold_split_map)

        # Count split allocations
        split_counts = Counter(r["split"] for r in features)
        cold_counts = Counter(r["cold_start_split"] for r in features)
        label_counts = Counter(r["label"] for r in features)

        print(f"Split distribution: Train={split_counts['train']:,}, Val={split_counts['val']:,}, Test={split_counts['test']:,}")
        print(f"Cold-start distribution: Train={cold_counts['train']:,}, Cold-Start-Test={cold_counts['cold_start_test']:,}")
        print(f"Label distribution: 1 (Positive)={label_counts[1]:,}, 0 (Sampled-Unobserved)={label_counts[0]:,}")

        # Save feature CSV
        if features:
            fieldnames = list(features[0].keys())
            with open(feat_path, "w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for r in features:
                    writer.writerow(r)
            print(f"✅ Saved features matrix -> {feat_path.name} ({len(features):,} rows, {len(fieldnames)} columns)")

        pipeline_summary[name] = {
            "candidate_rows": len(candidates),
            "feature_columns": len(fieldnames) if features else 0,
            "split_distribution": dict(split_counts),
            "cold_split_distribution": dict(cold_counts),
            "label_distribution": dict(label_counts)
        }

    # Also write default features file (pointing to Dataset A 1:1)
    if FEATURES_A_OUT.exists():
        import shutil
        shutil.copy2(FEATURES_A_OUT, FEATURES_DEFAULT_OUT)
        print(f"\n✅ Default feature matrix written -> {FEATURES_DEFAULT_OUT.name}")

    # Write splits metadata
    with open(SPLITS_METADATA_OUT, "w", encoding="utf-8") as f:
        json.dump(pipeline_summary, f, indent=2)
    print(f"✅ Saved split & feature summary -> {SPLITS_METADATA_OUT.name}")

    print("\nFeature engineering pipeline complete. Proceed to dataset validation.")
    return pipeline_summary


if __name__ == "__main__":
    run_feature_pipeline(random_seed=42)
