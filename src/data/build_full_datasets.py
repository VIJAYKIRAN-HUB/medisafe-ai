#!/usr/bin/env python3
"""
MediSafe AI — Phase 2.1: Full Positive-Pair Expansion & ML Dataset Correction
Script: src/data/build_full_datasets.py

Performs end-to-end extraction, positive-pair collapse, degree-aware negative sampling,
and feature engineering across the FULL eligible pharmaceutical DDI population.

Pipeline Objectives:
1. Ingests raw ddi_2026.csv and drugs_atc_cid.csv.
2. Filters strictly for pharmaceutical drugs (excludes food, ethanol, minerals, ions, chemicals).
3. Collapses multi-outcome pairs into single binary positive pairs (label = 1, known_observed_interaction).
4. Generates data/processed/ddi_pair_outcomes.csv preserving all underlying multi-outcome clinical labels.
5. Implements reproducible degree-aware negative sampling (RANDOM_SEED = 42) for:
   - Full 1:1 Dataset: N_pos + N_pos unobserved negatives (34,228 pairs)
   - Full 1:2 Dataset: N_pos + 2*N_pos unobserved negatives (51,342 pairs)
6. Constructs leakage-free feature matrices:
   - data/processed/ddi_ml_features_full_1to1.csv
   - data/processed/ddi_ml_features_full_1to2.csv
   - Degree features computed STRICTLY within the training split.
7. Generates pair-level 70/15/15 splits and cold-start inductive evaluation splits.
8. Preserves existing 100-pair development datasets as smoke-test artifacts.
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
RAW_DIR = WORKSPACE_ROOT / "19685458"
PROCESSED_DIR = WORKSPACE_ROOT / "data" / "processed"
METADATA_DIR = WORKSPACE_ROOT / "data" / "metadata"
REPORTS_DIR = WORKSPACE_ROOT / "reports"

RAW_DDI_FILE = RAW_DIR / "ddi_2026.csv"
RAW_DRUGS_FILE = RAW_DIR / "drugs_atc_cid.csv"

DRUGS_ONLY_FILE = PROCESSED_DIR / "ddi_drugs_only.csv"
PAIR_OUTCOMES_FILE = PROCESSED_DIR / "ddi_pair_outcomes.csv"
CANDIDATES_FULL_1TO1_FILE = PROCESSED_DIR / "ddi_ml_candidates_full_1to1.csv"
CANDIDATES_FULL_1TO2_FILE = PROCESSED_DIR / "ddi_ml_candidates_full_1to2.csv"
FEATURES_FULL_1TO1_FILE = PROCESSED_DIR / "ddi_ml_features_full_1to1.csv"
FEATURES_FULL_1TO2_FILE = PROCESSED_DIR / "ddi_ml_features_full_1to2.csv"

CONFIG_FILE = METADATA_DIR / "phase2_config.json"
SPLITS_FILE = METADATA_DIR / "phase2_splits.json"

# Non-drug entities blocklist
NON_DRUG_TERMS = {
    "ethanol", "caffeine", "d-glucose", "alcohol", "grapefruit", "tobacco",
    "calcium", "iron", "zinc", "copper", "aluminum", "aluminium",
    "lithium cation", "magnesium cation", "sulfate ion", "carbonate ion",
    "nitrate", "potassium alum", "acetate",
    "nadh", "nitric oxide", "hydrochloric acid", "water", "nitrogen",
    "oxygen", "carbon dioxide"
}


# ---------------------------------------------------------------------------
# Helper Normalization Functions
# ---------------------------------------------------------------------------
def normalize_text(text: Optional[str]) -> str:
    if text is None:
        return ""
    text = unicodedata.normalize("NFKC", str(text))
    text = text.strip()
    return re.sub(r"\s+", " ", text)


def canonicalize_drug(raw: str) -> str:
    return normalize_text(raw).lower()


def make_canonical_pair(drug1: str, drug2: str) -> Tuple[str, str, str]:
    """
    Produce strictly canonicalized pair representation:
    (drug_a_canonical, drug_b_canonical, pair_id) where drug_a_canonical < drug_b_canonical.
    Raises ValueError on self-pairs or empty strings.
    """
    da_norm = canonicalize_drug(drug1)
    db_norm = canonicalize_drug(drug2)
    if not da_norm or not db_norm:
        raise ValueError(f"Empty drug name encountered: '{drug1}', '{drug2}'")
    if da_norm == db_norm:
        raise ValueError(f"Self-pair detected: '{da_norm}' == '{db_norm}'")
    if da_norm < db_norm:
        da, db = da_norm, db_norm
    else:
        da, db = db_norm, da_norm
    pid = f"{da}||{db}"
    return da, db, pid


def is_pharma_drug(canon: str) -> bool:
    c = canon.lower().strip()
    if c in NON_DRUG_TERMS:
        return False
    if "cation" in c or " ion" in c:
        return False
    return True


def parse_atc(atc_str: str) -> List[str]:
    if not atc_str:
        return []
    return [c.strip().upper() for c in atc_str.split(";") if c.strip()]


def compute_jaccard(sa: Set[str], sb: Set[str]) -> float:
    if not sa or not sb:
        return 0.0
    union = sa | sb
    if not union:
        return 0.0
    return round(len(sa & sb) / len(union), 4)


def compute_max_prefix(codes_a: List[str], codes_b: List[str]) -> int:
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


# ---------------------------------------------------------------------------
# Core Pipeline Execution
# ---------------------------------------------------------------------------
def run_full_expansion_pipeline(random_seed: int = 42):
    print("=" * 80)
    print("MediSafe AI — Phase 2.1: Full Positive-Pair Expansion Pipeline")
    print("=" * 80)
    print(f"Random Seed: {random_seed}")

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    METADATA_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Ingest Drug Ontology & Metadata
    print("\n[Step 1] Ingesting Drug Ontology Grounding (drugs_atc_cid.csv)...")
    drug_metadata: Dict[str, Dict[str, str]] = {}
    with open(RAW_DRUGS_FILE, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            raw_name = row.get("drug_name", "")
            c = canonicalize_drug(raw_name)
            if not c or not is_pharma_drug(c):
                continue
            cid = (row.get("cid") or "").strip()
            atc = (row.get("atc_codes") or "").strip()
            if c not in drug_metadata:
                drug_metadata[c] = {"cid": cid, "atc": atc}
            else:
                if not drug_metadata[c]["cid"] and cid:
                    drug_metadata[c]["cid"] = cid
                if not drug_metadata[c]["atc"] and atc:
                    drug_metadata[c]["atc"] = atc
    print(f"  Loaded {len(drug_metadata):,} canonical pharmaceutical drugs from ontology.")

    # 2. Ingest Authoritative Phase 1 DDI Corpus (ddi_drugs_only.csv) & Collapse Positive Pairs
    print("\n[Step 2] Ingesting Authoritative Phase 1 DDI Corpus (ddi_drugs_only.csv)...")
    if not DRUGS_ONLY_FILE.exists():
        raise FileNotFoundError(f"Missing authoritative Phase 1 dataset: {DRUGS_ONLY_FILE}. Run clean_phase1_data.py first.")

    pair_outcomes: Dict[str, Set[str]] = defaultdict(set)
    pair_drug_map: Dict[str, Tuple[str, str]] = {}
    pos_degrees: Dict[str, int] = defaultdict(int)
    ingested_rows = 0

    with open(DRUGS_ONLY_FILE, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            raw_pid = row.get("pair_id", "")
            raw_da = row.get("drug_a_canonical", "")
            raw_db = row.get("drug_b_canonical", "")
            outcome = row.get("interaction_type_canonical", "")
            if not raw_pid or not raw_da or not raw_db:
                continue

            da, db, pid = make_canonical_pair(raw_da, raw_db)
            assert da < db, f"Canonical order violated during ingestion: {da} >= {db}"
            assert pid == raw_pid, f"Pair ID formula mismatch: {pid} != {raw_pid}"

            ingested_rows += 1
            pair_outcomes[pid].add(outcome)
            pair_drug_map[pid] = (da, db)

            # Ensure drug_metadata has CID and ATC from Phase 1 records
            cid_a = row.get("drug_a_pubchem_cid", "").strip()
            atc_a = row.get("drug_a_atc", "").strip()
            cid_b = row.get("drug_b_pubchem_cid", "").strip()
            atc_b = row.get("drug_b_atc", "").strip()

            c_raw_da = canonicalize_drug(raw_da)
            c_raw_db = canonicalize_drug(raw_db)

            if c_raw_da not in drug_metadata:
                drug_metadata[c_raw_da] = {"cid": cid_a, "atc": atc_a}
            else:
                if not drug_metadata[c_raw_da].get("cid") and cid_a:
                    drug_metadata[c_raw_da]["cid"] = cid_a
                if not drug_metadata[c_raw_da].get("atc") and atc_a:
                    drug_metadata[c_raw_da]["atc"] = atc_a

            if c_raw_db not in drug_metadata:
                drug_metadata[c_raw_db] = {"cid": cid_b, "atc": atc_b}
            else:
                if not drug_metadata[c_raw_db].get("cid") and cid_b:
                    drug_metadata[c_raw_db]["cid"] = cid_b
                if not drug_metadata[c_raw_db].get("atc") and atc_b:
                    drug_metadata[c_raw_db]["atc"] = atc_b

    total_pos_pairs = len(pair_outcomes)
    all_interacting_drugs = set()
    for pid, (da, db) in pair_drug_map.items():
        assert da < db, f"Canonical order violated in pair_drug_map: {da} >= {db}"
        all_interacting_drugs.add(da)
        all_interacting_drugs.add(db)
        pos_degrees[da] += 1
        pos_degrees[db] += 1

    multi_outcome_count = sum(1 for p, outs in pair_outcomes.items() if len(outs) > 1)
    single_outcome_count = total_pos_pairs - multi_outcome_count

    print(f"  Authoritative Phase 1 Interaction Rows Ingested: {ingested_rows:,}")
    print(f"  Total Unique Canonical Positive Pairs:           {total_pos_pairs:,}")
    print(f"  Unique Pharmaceutical Drugs Involved:            {len(all_interacting_drugs):,}")
    print(f"  Single-Outcome Positive Pairs:                   {single_outcome_count:,} ({single_outcome_count/total_pos_pairs*100:.1f}%)")
    print(f"  Multi-Outcome Positive Pairs:                    {multi_outcome_count:,} ({multi_outcome_count/total_pos_pairs*100:.1f}%)")

    # 3. Write Pair Outcomes Table (ddi_pair_outcomes.csv)
    print("\n[Step 3] Writing ddi_pair_outcomes.csv...")
    outcome_rows = []
    for pid in sorted(pair_outcomes.keys()):
        da, db = pair_drug_map[pid]
        assert da < db, f"Step 3 assertion failed: {da} >= {db} for pair {pid}"
        assert pid == f"{da}||{db}", f"Step 3 PID mismatch: {pid} != {da}||{db}"
        outs = sorted(list(pair_outcomes[pid]))
        outcome_rows.append({
            "pair_id": pid,
            "drug_a_canonical": da,
            "drug_b_canonical": db,
            "known_interaction": 1,
            "interaction_outcome_count": len(outs),
            "interaction_outcomes": "|".join(outs)
        })

    with open(PAIR_OUTCOMES_FILE, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "pair_id", "drug_a_canonical", "drug_b_canonical",
            "known_interaction", "interaction_outcome_count", "interaction_outcomes"
        ])
        writer.writeheader()
        for r in outcome_rows:
            writer.writerow(r)
    print(f"  ✅ Saved {PAIR_OUTCOMES_FILE.name} ({len(outcome_rows):,} unique positive pairs)")

    # 4. Generate Degree-Aware Negative Samples
    print("\n[Step 4] Performing Full Degree-Aware Negative Sampling (seed=42)...")
    drug_universe = sorted(list(all_interacting_drugs | {d for d in drug_metadata.keys() if is_pharma_drug(d)}))
    drug_weights = [pos_degrees.get(d, 0) + 1 for d in drug_universe]

    rng = random.Random(random_seed)
    positive_pair_ids = set(pair_outcomes.keys())

    def sample_negatives(count_needed: int, excluded_pids: Set[str]) -> List[Dict[str, Any]]:
        sampled = []
        sampled_ids = set()
        max_attempts = count_needed * 300
        attempts = 0
        while len(sampled) < count_needed and attempts < max_attempts:
            attempts += 1
            d1, d2 = rng.choices(drug_universe, weights=drug_weights, k=2)
            if d1 == d2:
                continue
            da, db, pid = make_canonical_pair(d1, d2)
            assert da < db, f"Step 4 negative sample assertion failed: {da} >= {db}"
            assert pid == f"{da}||{db}", f"Step 4 PID mismatch: {pid} != {da}||{db}"
            if pid in positive_pair_ids or pid in excluded_pids or pid in sampled_ids:
                continue
            sampled_ids.add(pid)
            sampled.append({
                "pair_id": pid,
                "drug_a_canonical": da,
                "drug_b_canonical": db,
                "drug_a_atc": drug_metadata.get(da, {}).get("atc", ""),
                "drug_b_atc": drug_metadata.get(db, {}).get("atc", ""),
                "label": 0,
                "label_source": "sampled_unobserved"
            })
        return sampled

    # Full 1:1 Negatives (N_pos)
    negatives_full_1to1 = sample_negatives(total_pos_pairs, excluded_pids=set())
    print(f"  Generated {len(negatives_full_1to1):,} degree-aware sampled-unobserved negatives (1:1 ratio).")

    # Full 1:2 Negatives (2*N_pos)
    neg_1to1_ids = {p["pair_id"] for p in negatives_full_1to1}
    negatives_full_part2 = sample_negatives(total_pos_pairs, excluded_pids=neg_1to1_ids)
    negatives_full_1to2 = negatives_full_1to1 + negatives_full_part2
    print(f"  Generated {len(negatives_full_1to2):,} degree-aware sampled-unobserved negatives (1:2 ratio).")

    # Build Positive Candidate List
    pos_candidates = []
    for pid in sorted(pair_drug_map.keys()):
        da, db = pair_drug_map[pid]
        assert da < db, f"Step 4 positive candidate assertion failed: {da} >= {db}"
        assert pid == f"{da}||{db}", f"Step 4 PID mismatch: {pid} != {da}||{db}"
        pos_candidates.append({
            "pair_id": pid,
            "drug_a_canonical": da,
            "drug_b_canonical": db,
            "drug_a_atc": drug_metadata.get(da, {}).get("atc", ""),
            "drug_b_atc": drug_metadata.get(db, {}).get("atc", ""),
            "label": 1,
            "label_source": "known_observed_interaction"
        })

    candidates_full_1to1 = pos_candidates + negatives_full_1to1
    candidates_full_1to2 = pos_candidates + negatives_full_1to2

    # Robust pre-write assertions on every candidate
    for c in candidates_full_1to1:
        assert c["drug_a_canonical"] < c["drug_b_canonical"], f"Order violation in candidate 1:1: {c}"
        assert c["pair_id"] == f"{c['drug_a_canonical']}||{c['drug_b_canonical']}", f"PID mismatch in candidate 1:1: {c}"
    for c in candidates_full_1to2:
        assert c["drug_a_canonical"] < c["drug_b_canonical"], f"Order violation in candidate 1:2: {c}"
        assert c["pair_id"] == f"{c['drug_a_canonical']}||{c['drug_b_canonical']}", f"PID mismatch in candidate 1:2: {c}"

    # Deterministic shuffle
    rng.shuffle(candidates_full_1to1)
    rng.shuffle(candidates_full_1to2)

    # 5. Write Full Candidate Datasets
    print("\n[Step 5] Writing Full Candidate CSVs...")
    cand_fields = ["pair_id", "drug_a_canonical", "drug_b_canonical", "drug_a_atc", "drug_b_atc", "label", "label_source"]
    
    with open(CANDIDATES_FULL_1TO1_FILE, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cand_fields)
        w.writeheader()
        for r in candidates_full_1to1:
            w.writerow(r)
    print(f"  ✅ Saved {CANDIDATES_FULL_1TO1_FILE.name} ({len(candidates_full_1to1):,} rows)")

    with open(CANDIDATES_FULL_1TO2_FILE, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cand_fields)
        w.writeheader()
        for r in candidates_full_1to2:
            w.writerow(r)
    print(f"  ✅ Saved {CANDIDATES_FULL_1TO2_FILE.name} ({len(candidates_full_1to2):,} rows)")

    # 6. Build Feature Matrices with Split Isolation
    print("\n[Step 6] Constructing Leakage-Free Pairwise Features...")
    
    def build_features(candidates: List[Dict[str, Any]], feat_file: Path):
        # Transductive Splits (70% Train, 15% Val, 15% Test)
        pids = sorted(list({c["pair_id"] for c in candidates}))
        rng_split = random.Random(random_seed)
        rng_split.shuffle(pids)

        n_train = int(len(pids) * 0.70)
        n_val = int(len(pids) * 0.15)

        train_pids = set(pids[:n_train])
        val_pids = set(pids[n_train:n_train + n_val])
        test_pids = set(pids[n_train + n_val:])

        # Cold-Start Test Selection (15% held-out drugs)
        all_drugs_in_cand = sorted(list({c["drug_a_canonical"] for c in candidates} | {c["drug_b_canonical"] for c in candidates}))
        rng_split.shuffle(all_drugs_in_cand)
        n_cold_drugs = int(len(all_drugs_in_cand) * 0.15)
        cold_drugs = set(all_drugs_in_cand[:n_cold_drugs])

        # Compute Training Degrees STRICTLY on train split
        train_degrees = defaultdict(int)
        for c in candidates:
            if c["pair_id"] in train_pids:
                train_degrees[c["drug_a_canonical"]] += 1
                train_degrees[c["drug_b_canonical"]] += 1

        feature_rows = []
        for c in candidates:
            pid = c["pair_id"]
            da = c["drug_a_canonical"]
            db = c["drug_b_canonical"]
            assert da < db, f"Step 6 feature row assertion failed: {da} >= {db}"
            assert pid == f"{da}||{db}", f"Step 6 PID mismatch: {pid} != {da}||{db}"
            label = int(c["label"])
            label_source = c["label_source"]

            split = "train" if pid in train_pids else ("val" if pid in val_pids else "test")
            cold_split = "cold_start_test" if (da in cold_drugs or db in cold_drugs) else "train"

            meta_a = drug_metadata.get(da, {})
            meta_b = drug_metadata.get(db, {})

            cid_a = meta_a.get("cid", "")
            cid_b = meta_b.get("cid", "")

            codes_a = parse_atc(c.get("drug_a_atc") or meta_a.get("atc", ""))
            codes_b = parse_atc(c.get("drug_b_atc") or meta_b.get("atc", ""))

            l1_a = {x[:1] for x in codes_a if len(x) >= 1}
            l1_b = {x[:1] for x in codes_b if len(x) >= 1}
            l2_a = {x[:3] for x in codes_a if len(x) >= 3}
            l2_b = {x[:3] for x in codes_b if len(x) >= 3}
            l3_a = {x[:4] for x in codes_a if len(x) >= 4}
            l3_b = {x[:4] for x in codes_b if len(x) >= 4}
            l4_a = {x[:5] for x in codes_a if len(x) >= 5}
            l4_b = {x[:5] for x in codes_b if len(x) >= 5}

            all_l1 = l1_a | l1_b

            deg_a = train_degrees.get(da, 0)
            deg_b = train_degrees.get(db, 0)

            row = {
                "pair_id": pid,
                "drug_a_canonical": da,
                "drug_b_canonical": db,
                "has_cid_a": int(bool(cid_a)),
                "has_cid_b": int(bool(cid_b)),
                "both_have_cid": int(bool(cid_a and cid_b)),
                "num_atc_a": len(codes_a),
                "num_atc_b": len(codes_b),
                "atc_missing_flag": int(len(codes_a) == 0 or len(codes_b) == 0),
                "same_atc_l1": int(bool(l1_a & l1_b)),
                "same_atc_l2": int(bool(l2_a & l2_b)),
                "same_atc_l3": int(bool(l3_a & l3_b)),
                "same_atc_l4": int(bool(l4_a & l4_b)),
                "atc_l1_jaccard": compute_jaccard(l1_a, l1_b),
                "atc_l2_jaccard": compute_jaccard(l2_a, l2_b),
                "atc_l3_jaccard": compute_jaccard(l3_a, l3_b),
                "atc_l4_jaccard": compute_jaccard(l4_a, l4_b),
                "max_atc_prefix_depth": compute_max_prefix(codes_a, codes_b),
                "is_c_cardiovascular": int("C" in all_l1),
                "is_n_nervous": int("N" in all_l1),
                "is_b_blood": int("B" in all_l1),
                "is_j_antiinfective": int("J" in all_l1),
                "train_degree_drug_a": deg_a,
                "train_degree_drug_b": deg_b,
                "train_degree_sum": deg_a + deg_b,
                "train_degree_diff": abs(deg_a - deg_b),
                "split": split,
                "cold_start_split": cold_split,
                "label": label,
                "label_source": label_source
            }
            feature_rows.append(row)

        for r in feature_rows:
            assert r["drug_a_canonical"] < r["drug_b_canonical"], f"Feature row canonical order violated: {r['pair_id']}"
            assert r["pair_id"] == f"{r['drug_a_canonical']}||{r['drug_b_canonical']}", f"Feature row PID mismatch: {r['pair_id']}"

        with open(feat_file, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(feature_rows[0].keys()))
            w.writeheader()
            for r in feature_rows:
                w.writerow(r)
        print(f"  ✅ Saved {feat_file.name} ({len(feature_rows):,} rows)")
        return len(train_pids), len(val_pids), len(test_pids), len(cold_drugs)

    tr1, v1, te1, cd1 = build_features(candidates_full_1to1, FEATURES_FULL_1TO1_FILE)
    tr2, v2, te2, cd2 = build_features(candidates_full_1to2, FEATURES_FULL_1TO2_FILE)

    print("\n[Step 7] Updating Metadata & Splits Configurations...")
    splits_summary = {
        "project": "MediSafe AI",
        "phase": "Phase 2.1: Full Expansion",
        "random_seed": random_seed,
        "datasets": {
            "dev_1to1": {
                "positive": 100,
                "negative": 100,
                "total": 200,
                "ratio": "1:1",
                "role": "development_smoke_test"
            },
            "dev_1to2": {
                "positive": 100,
                "negative": 200,
                "total": 300,
                "ratio": "1:2",
                "role": "development_smoke_test"
            },
            "full_1to1": {
                "positive": total_pos_pairs,
                "negative": len(negatives_full_1to1),
                "total": len(candidates_full_1to1),
                "ratio": "1:1",
                "splits": {"train": tr1, "val": v1, "test": te1},
                "held_out_cold_drugs": cd1,
                "role": "primary_ml_benchmark"
            },
            "full_1to2": {
                "positive": total_pos_pairs,
                "negative": len(negatives_full_1to2),
                "total": len(candidates_full_1to2),
                "ratio": "1:2",
                "splits": {"train": tr2, "val": v2, "test": te2},
                "held_out_cold_drugs": cd2,
                "role": "clinical_imbalance_benchmark"
            }
        }
    }

    with open(SPLITS_FILE, "w", encoding="utf-8") as f:
        json.dump(splits_summary, f, indent=2)
    print(f"  ✅ Saved {SPLITS_FILE.name}")

    print("\nFull-scale dataset construction complete! Proceed to validation.")


if __name__ == "__main__":
    run_full_expansion_pipeline(random_seed=42)
