#!/usr/bin/env python3
"""
MediSafe AI — Phase 2: Validation, Negative Sampling & Feature Engineering
Script: src/data/create_negative_samples.py

Implements reproducible negative sampling under the Open-World / Positive-Unlabeled (PU)
Pharmacology Assumption.

Key Rules & Design:
1. Target Label Contract:
   - label = 1: known_observed_interaction (FDA DailyMed package insert corpus)
   - label = 0: sampled_unobserved (sampled complement pair)
   - NEVER designate label = 0 as "safe", "clinically safe", or "no interaction".
2. Drug Universe:
   - Drawn exclusively from the pharmaceutical drug universe (entity_type == 'drug').
   - Excludes non-drug entities: food (ethanol, caffeine), minerals, ions, chemicals.
3. Candidate Exclusion:
   - Bipartite pair exclusion against all known positive pairs (both forward and reversed).
   - Self-pairs (drug_a == drug_b) strictly disallowed.
   - Deterministic canonical pair_id: min(a,b) + "||" + max(a,b).
4. Sampling Strategies:
   - Strategy 1: Uniform Random Negative Sampling.
   - Strategy 2: Degree-Aware / Frequency-Stratified Negative Sampling (mitigates hub node bias).
5. Dataset Generation:
   - Dataset A: 1:1 positive-to-negative ratio.
   - Dataset B: 1:2 positive-to-negative ratio.
6. Negative Sampling Bias Analysis:
   - Compares marginal degree distributions, ATC Level 1 proportions, and PubChem CID coverage.
7. Reproducibility:
   - Fixed deterministic random seed (default: 42).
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

DRUG_MASTER_FILE = PROCESSED_DIR / "drug_master.csv"
DDI_CLEAN_FILE = PROCESSED_DIR / "ddi_master_clean.csv"
DDI_DRUGS_ONLY_FILE = PROCESSED_DIR / "ddi_drugs_only.csv"

CANDIDATES_A_OUT = PROCESSED_DIR / "ddi_ml_candidates_1to1.csv"
CANDIDATES_B_OUT = PROCESSED_DIR / "ddi_ml_candidates_1to2.csv"
CANDIDATES_DEFAULT_OUT = PROCESSED_DIR / "ddi_ml_candidates.csv"

# ---------------------------------------------------------------------------
# Non-Drug Entity Blocklist
# ---------------------------------------------------------------------------
NON_DRUG_TERMS = {
    # Food & social
    "ethanol", "caffeine", "d-glucose", "alcohol", "grapefruit", "tobacco",
    # Minerals
    "calcium", "iron", "zinc", "copper", "aluminum", "aluminium",
    # Ions
    "lithium cation", "magnesium cation", "sulfate ion", "carbonate ion",
    "nitrate", "potassium alum", "acetate",
    # Biochemicals & chemicals
    "nadh", "nitric oxide", "hydrochloric acid", "water", "nitrogen",
    "oxygen", "carbon dioxide"
}


# ---------------------------------------------------------------------------
# Normalization Utilities
# ---------------------------------------------------------------------------
def normalize_text(text: Optional[str]) -> str:
    """Normalize Unicode (NFKC), strip whitespace, and collapse spaces."""
    if text is None:
        return ""
    text = unicodedata.normalize("NFKC", str(text))
    text = text.strip()
    return re.sub(r"\s+", " ", text)


def canonicalize_drug_name(raw_name: str) -> str:
    """Produce lowercase canonical matching string."""
    return normalize_text(raw_name).lower()


def build_canonical_pair_id(drug_a: str, drug_b: str) -> str:
    """Deterministic, symmetric pair identifier."""
    da = drug_a.lower().strip()
    db = drug_b.lower().strip()
    return f"{min(da, db)}||{max(da, db)}"


def is_pharmaceutical_drug(drug_canonical: str) -> bool:
    """Filter out non-drug entities (food, mineral, ion, chemical)."""
    c = drug_canonical.lower().strip()
    if c in NON_DRUG_TERMS:
        return False
    if "cation" in c or " ion" in c:
        return False
    return True


# ---------------------------------------------------------------------------
# Drug Metadata & Ontology Ingestion
# ---------------------------------------------------------------------------
class DrugCatalog:
    """Encapsulates the canonical pharmaceutical drug universe and ATC/CID mappings."""

    def __init__(self):
        self.drugs: Dict[str, Dict[str, Any]] = {}
        self.pharmaceutical_drugs: List[str] = []
        self._load()

    def _load(self):
        # Prefer drug_master.csv if available; otherwise parse drugs_atc_cid.csv
        if DRUG_MASTER_FILE.exists():
            with open(DRUG_MASTER_FILE, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    c_name = row["drug_canonical"]
                    e_type = row.get("entity_type", "drug")
                    self.drugs[c_name] = {
                        "drug_canonical": c_name,
                        "display_name": row.get("drug_display_name", c_name.title()),
                        "cid": (row.get("pubchem_cid") or "").strip(),
                        "atc": (row.get("atc_code") or "").strip(),
                        "entity_type": e_type
                    }
        elif RAW_DRUGS_FILE.exists():
            with open(RAW_DRUGS_FILE, "r", encoding="utf-8", errors="replace") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    raw_drug = row.get("drug_name", "")
                    c_name = canonicalize_drug_name(raw_drug)
                    if not c_name:
                        continue
                    cid = (row.get("cid") or "").strip()
                    atc = (row.get("atc_codes") or "").strip()
                    e_type = "drug" if is_pharmaceutical_drug(c_name) else "non_drug"
                    if c_name not in self.drugs:
                        self.drugs[c_name] = {
                            "drug_canonical": c_name,
                            "display_name": normalize_text(raw_drug),
                            "cid": cid,
                            "atc": atc,
                            "entity_type": e_type
                        }
                    else:
                        if not self.drugs[c_name]["cid"] and cid:
                            self.drugs[c_name]["cid"] = cid
                        if not self.drugs[c_name]["atc"] and atc:
                            self.drugs[c_name]["atc"] = atc

        # Filter strictly for pharmaceutical drugs
        self.pharmaceutical_drugs = sorted([
            d for d, meta in self.drugs.items()
            if meta.get("entity_type") == "drug" and is_pharmaceutical_drug(d)
        ])

    def get_atc(self, drug_canonical: str) -> str:
        return self.drugs.get(drug_canonical, {}).get("atc", "")

    def get_cid(self, drug_canonical: str) -> str:
        return self.drugs.get(drug_canonical, {}).get("cid", "")


# ---------------------------------------------------------------------------
# Interaction Corpus Ingestion
# ---------------------------------------------------------------------------
def load_positive_interactions(catalog: DrugCatalog) -> Tuple[List[Dict[str, Any]], Set[str], Dict[str, int]]:
    """
    Ingests positive DDI corpus, filtering strictly for pairs where both drugs
    belong to the pharmaceutical drug universe.
    Returns:
      1. positive_records: List of unique positive pair dicts
      2. positive_pair_ids: Set of canonical pair_id strings
      3. drug_positive_degrees: Marginal degree of each drug in the positive graph
    """
    source_file = DDI_DRUGS_ONLY_FILE if DDI_DRUGS_ONLY_FILE.exists() else (
        DDI_CLEAN_FILE if DDI_CLEAN_FILE.exists() else RAW_DDI_FILE
    )

    seen_pairs: Dict[str, Dict[str, Any]] = {}
    pair_outcomes: Dict[str, Set[str]] = defaultdict(set)
    drug_degrees: Dict[str, int] = defaultdict(int)

    with open(source_file, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f)
        header = next(reader)

        # Detect columns
        is_raw = "drug 1" in header or "drug_1" in header
        is_clean = "pair_id" in header

        for row in reader:
            if not row or len(row) < 3:
                continue

            if is_clean:
                d1 = canonicalize_drug_name(row[header.index("drug_a_canonical")])
                d2 = canonicalize_drug_name(row[header.index("drug_b_canonical")])
                outcome = normalize_text(row[header.index("interaction_type_canonical")])
                # Check entity types if available
                if "entity_type_a" in header and "entity_type_b" in header:
                    if row[header.index("entity_type_a")] != "drug" or row[header.index("entity_type_b")] != "drug":
                        continue
            else:
                d1 = canonicalize_drug_name(row[0])
                d2 = canonicalize_drug_name(row[1])
                outcome = normalize_text(row[2]).lower()

            if not d1 or not d2 or d1 == d2:
                continue

            # Ensure both are in the pharmaceutical drug universe
            if not is_pharmaceutical_drug(d1) or not is_pharmaceutical_drug(d2):
                continue

            # Canonical order
            da = min(d1, d2)
            db = max(d1, d2)
            pid = f"{da}||{db}"

            pair_outcomes[pid].add(outcome)

            if pid not in seen_pairs:
                # Add to catalog if not present
                if da not in catalog.drugs:
                    catalog.drugs[da] = {"drug_canonical": da, "atc": "", "cid": "", "entity_type": "drug"}
                    if da not in catalog.pharmaceutical_drugs:
                        catalog.pharmaceutical_drugs.append(da)
                if db not in catalog.drugs:
                    catalog.drugs[db] = {"drug_canonical": db, "atc": "", "cid": "", "entity_type": "drug"}
                    if db not in catalog.pharmaceutical_drugs:
                        catalog.pharmaceutical_drugs.append(db)

                seen_pairs[pid] = {
                    "pair_id": pid,
                    "drug_a_canonical": da,
                    "drug_b_canonical": db,
                    "drug_a_atc": catalog.get_atc(da),
                    "drug_b_atc": catalog.get_atc(db),
                    "label": 1,
                    "label_source": "known_observed_interaction",
                    "source_dataset": "DailyMed_2026_FDA"
                }
                drug_degrees[da] += 1
                drug_degrees[db] += 1

    catalog.pharmaceutical_drugs.sort()
    positive_records = list(seen_pairs.values())
    positive_pair_ids = set(seen_pairs.keys())
    return positive_records, positive_pair_ids, drug_degrees


# ---------------------------------------------------------------------------
# Negative Sampling Engine
# ---------------------------------------------------------------------------
class NegativeSampler:
    """
    Generates reproducible sampled-unobserved drug pairs under the Positive-Unlabeled assumption.
    Supports Uniform Random Sampling and Degree-Aware Stratified Sampling.
    """

    def __init__(self, catalog: DrugCatalog, positive_pair_ids: Set[str], drug_positive_degrees: Dict[str, int], random_seed: int = 42):
        self.catalog = catalog
        self.positive_pair_ids = positive_pair_ids
        self.drug_positive_degrees = drug_positive_degrees
        self.random_seed = random_seed
        self.drugs = [d for d in catalog.pharmaceutical_drugs if d in drug_positive_degrees or d in catalog.drugs]
        self.rng = random.Random(random_seed)

    def sample_uniform(self, count: int, exclude_existing_negatives: Optional[Set[str]] = None) -> List[Dict[str, Any]]:
        """
        Samples unobserved drug pairs uniformly at random from the complement of the interaction graph.
        Guarantees:
        - drug_a != drug_b
        - canonical pair_id not in positive_pair_ids
        - canonical pair_id not in exclude_existing_negatives
        """
        excluded = set(self.positive_pair_ids)
        if exclude_existing_negatives:
            excluded |= exclude_existing_negatives

        sampled_negatives: List[Dict[str, Any]] = []
        sampled_pair_ids: Set[str] = set()

        num_drugs = len(self.drugs)
        if num_drugs < 2:
            raise ValueError("Insufficient drugs in pharmaceutical universe to sample pairs.")

        max_attempts = count * 200
        attempts = 0

        while len(sampled_negatives) < count and attempts < max_attempts:
            attempts += 1
            i = self.rng.randint(0, num_drugs - 1)
            j = self.rng.randint(0, num_drugs - 1)
            if i == j:
                continue

            d1 = self.drugs[i]
            d2 = self.drugs[j]
            da = min(d1, d2)
            db = max(d1, d2)
            pid = f"{da}||{db}"

            if pid in excluded or pid in sampled_pair_ids:
                continue

            sampled_pair_ids.add(pid)
            sampled_negatives.append({
                "pair_id": pid,
                "drug_a_canonical": da,
                "drug_b_canonical": db,
                "drug_a_atc": self.catalog.get_atc(da),
                "drug_b_atc": self.catalog.get_atc(db),
                "label": 0,
                "label_source": "sampled_unobserved",
                "sampling_strategy": "uniform_random",
                "random_seed": self.random_seed
            })

        if len(sampled_negatives) < count:
            raise RuntimeError(f"Could only generate {len(sampled_negatives)} negative pairs out of {count} requested.")

        return sampled_negatives

    def sample_degree_aware(self, count: int, exclude_existing_negatives: Optional[Set[str]] = None) -> List[Dict[str, Any]]:
        """
        Samples unobserved drug pairs with probability proportional to marginal positive degree.
        Mitigates hub-memorization bias by ensuring negative pairs feature high-degree drugs
        with frequencies resembling the positive graph.
        """
        excluded = set(self.positive_pair_ids)
        if exclude_existing_negatives:
            excluded |= exclude_existing_negatives

        # Construct weighted selection pool based on positive degree
        # Smooth with Laplace add-1 so zero/low-degree drugs retain non-zero chance
        drug_weights = [self.drug_positive_degrees.get(d, 0) + 1 for d in self.drugs]

        sampled_negatives: List[Dict[str, Any]] = []
        sampled_pair_ids: Set[str] = set()

        max_attempts = count * 250
        attempts = 0

        while len(sampled_negatives) < count and attempts < max_attempts:
            attempts += 1
            # Weighted choice for drug A and drug B
            d1, d2 = self.rng.choices(self.drugs, weights=drug_weights, k=2)
            if d1 == d2:
                continue

            da = min(d1, d2)
            db = max(d1, d2)
            pid = f"{da}||{db}"

            if pid in excluded or pid in sampled_pair_ids:
                continue

            sampled_pair_ids.add(pid)
            sampled_negatives.append({
                "pair_id": pid,
                "drug_a_canonical": da,
                "drug_b_canonical": db,
                "drug_a_atc": self.catalog.get_atc(da),
                "drug_b_atc": self.catalog.get_atc(db),
                "label": 0,
                "label_source": "sampled_unobserved",
                "sampling_strategy": "degree_aware",
                "random_seed": self.random_seed
            })

        if len(sampled_negatives) < count:
            # Fall back to uniform sampling to complete the required count
            remainder = count - len(sampled_negatives)
            fallback = self.sample_uniform(remainder, exclude_existing_negatives=excluded | sampled_pair_ids)
            for item in fallback:
                item["sampling_strategy"] = "degree_aware_hybrid"
            sampled_negatives.extend(fallback)

        return sampled_negatives


# ---------------------------------------------------------------------------
# Bias Analysis Engine
# ---------------------------------------------------------------------------
def analyze_sampling_bias(
    positive_records: List[Dict[str, Any]],
    uniform_negatives: List[Dict[str, Any]],
    degree_negatives: List[Dict[str, Any]],
    catalog: DrugCatalog
) -> Dict[str, Any]:
    """
    Computes comparative distributional statistics across:
    1. Positive interactions (label = 1)
    2. Uniformly sampled unobserved pairs (label = 0)
    3. Degree-aware sampled unobserved pairs (label = 0)
    """
    def compute_degree_stats(pairs: List[Dict[str, Any]]) -> Dict[str, Any]:
        deg = Counter()
        for p in pairs:
            deg[p["drug_a_canonical"]] += 1
            deg[p["drug_b_canonical"]] += 1
        values = list(deg.values()) if deg else [0]
        values.sort()
        mean_deg = sum(values) / len(values) if values else 0.0
        median_deg = values[len(values) // 2] if values else 0.0
        max_deg = values[-1] if values else 0
        return {
            "unique_drugs": len(deg),
            "mean_degree": round(mean_deg, 2),
            "median_degree": round(median_deg, 2),
            "max_degree": max_deg,
            "top_5_hubs": deg.most_common(5)
        }

    def compute_atc_l1_dist(pairs: List[Dict[str, Any]]) -> Dict[str, float]:
        l1_counts = Counter()
        total = 0
        for p in pairs:
            for d in [p["drug_a_canonical"], p["drug_b_canonical"]]:
                atc = catalog.get_atc(d)
                if atc:
                    codes = [c.strip() for c in atc.split(";") if c.strip()]
                    for c in codes:
                        l1 = c[0].upper()
                        l1_counts[l1] += 1
                        total += 1
                else:
                    l1_counts["UNMAPPED"] += 1
                    total += 1
        dist = {k: round(v / total, 4) for k, v in l1_counts.most_common()} if total else {}
        return dist

    def compute_cid_coverage(pairs: List[Dict[str, Any]]) -> float:
        total = 0
        with_cid = 0
        for p in pairs:
            for d in [p["drug_a_canonical"], p["drug_b_canonical"]]:
                total += 1
                if catalog.get_cid(d):
                    with_cid += 1
        return round(with_cid / total, 4) if total else 0.0

    return {
        "positive": {
            "count": len(positive_records),
            "degree_stats": compute_degree_stats(positive_records),
            "atc_l1_distribution": compute_atc_l1_dist(positive_records),
            "pubchem_cid_coverage": compute_cid_coverage(positive_records)
        },
        "uniform_negatives": {
            "count": len(uniform_negatives),
            "degree_stats": compute_degree_stats(uniform_negatives),
            "atc_l1_distribution": compute_atc_l1_dist(uniform_negatives),
            "pubchem_cid_coverage": compute_cid_coverage(uniform_negatives)
        },
        "degree_aware_negatives": {
            "count": len(degree_negatives),
            "degree_stats": compute_degree_stats(degree_negatives),
            "atc_l1_distribution": compute_atc_l1_dist(degree_negatives),
            "pubchem_cid_coverage": compute_cid_coverage(degree_negatives)
        }
    }


# ---------------------------------------------------------------------------
# Pipeline Execution
# ---------------------------------------------------------------------------
def run_negative_sampling_pipeline(random_seed: int = 42) -> Dict[str, Any]:
    print("=" * 80)
    print("MediSafe AI — Phase 2: Negative Sampling Module")
    print("=" * 80)
    print(f"Random Seed: {random_seed}")

    # Ensure output directories exist
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    METADATA_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Ingest Drug Catalog
    catalog = DrugCatalog()
    print(f"Total Canonical Drugs in Catalog: {len(catalog.drugs):,}")
    print(f"Pharmaceutical Drugs Universe:    {len(catalog.pharmaceutical_drugs):,}")

    # 2. Ingest Positive Interactions
    pos_records, pos_pair_ids, pos_degrees = load_positive_interactions(catalog)
    num_pos = len(pos_records)
    print(f"Canonical Positive Interaction Pairs: {num_pos:,}")
    print(f"Unique Interacting Drugs:              {len(pos_degrees):,}")

    # 3. Initialize Sampler
    sampler = NegativeSampler(
        catalog=catalog,
        positive_pair_ids=pos_pair_ids,
        drug_positive_degrees=pos_degrees,
        random_seed=random_seed
    )

    # 4. Generate Dataset A: 1:1 Ratio (Balanced)
    print("\n--- Generating Dataset A (1:1 Ratio: 1 Pos : 1 Neg) ---")
    neg_1to1 = sampler.sample_degree_aware(count=num_pos)
    candidates_1to1 = pos_records + neg_1to1
    # Shuffle deterministically
    rng_shuffle = random.Random(random_seed)
    rng_shuffle.shuffle(candidates_1to1)

    # 5. Generate Dataset B: 1:2 Ratio (Imbalanced Sensitivity Benchmark)
    print("--- Generating Dataset B (1:2 Ratio: 1 Pos : 2 Neg) ---")
    neg_1to2_part2 = sampler.sample_degree_aware(
        count=num_pos,
        exclude_existing_negatives={p["pair_id"] for p in neg_1to1}
    )
    neg_1to2 = neg_1to1 + neg_1to2_part2
    candidates_1to2 = pos_records + neg_1to2
    rng_shuffle.shuffle(candidates_1to2)

    # 6. Sample Uniform Negatives for Bias Comparison
    print("--- Generating Uniform Random Negatives for Comparative Bias Analysis ---")
    uniform_negatives = sampler.sample_uniform(count=min(num_pos, 5000))
    degree_sample_subset = neg_1to1[:min(num_pos, 5000)]
    pos_sample_subset = pos_records[:min(num_pos, 5000)]

    bias_analysis = analyze_sampling_bias(
        positive_records=pos_sample_subset,
        uniform_negatives=uniform_negatives,
        degree_aware_negatives=degree_sample_subset,
        catalog=catalog
    )

    # 7. Write Artifacts
    fieldnames = [
        "pair_id", "drug_a_canonical", "drug_b_canonical",
        "drug_a_atc", "drug_b_atc", "label", "label_source"
    ]

    def write_csv(filepath: Path, rows: List[Dict[str, Any]]):
        with open(filepath, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for r in rows:
                writer.writerow(r)
        print(f"  [SAVED] {filepath.name} ({len(rows):,} rows)")

    print("\nSaving Candidate Datasets:")
    write_csv(CANDIDATES_A_OUT, candidates_1to1)
    write_csv(CANDIDATES_B_OUT, candidates_1to2)
    # Default candidates points to Dataset A (1:1 standard baseline)
    write_csv(CANDIDATES_DEFAULT_OUT, candidates_1to1)

    # 8. Save Sampling Metadata Manifest
    sampling_manifest = {
        "module": "create_negative_samples.py",
        "random_seed": random_seed,
        "positive_pairs_count": num_pos,
        "dataset_a_1to1": {
            "positive_count": num_pos,
            "negative_count": len(neg_1to1),
            "total_count": len(candidates_1to1),
            "negative_strategy": "degree_aware_stratified"
        },
        "dataset_b_1to2": {
            "positive_count": num_pos,
            "negative_count": len(neg_1to2),
            "total_count": len(candidates_1to2),
            "negative_strategy": "degree_aware_stratified"
        },
        "bias_analysis_summary": {
            "positive_mean_degree": bias_analysis["positive"]["degree_stats"]["mean_degree"],
            "uniform_negative_mean_degree": bias_analysis["uniform_negatives"]["degree_stats"]["mean_degree"],
            "degree_aware_negative_mean_degree": bias_analysis["degree_aware_negatives"]["degree_stats"]["mean_degree"],
            "positive_cid_coverage": bias_analysis["positive"]["pubchem_cid_coverage"],
            "degree_aware_cid_coverage": bias_analysis["degree_aware_negatives"]["pubchem_cid_coverage"]
        }
    }

    manifest_path = METADATA_DIR / "negative_sampling_manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(sampling_manifest, f, indent=2)
    print(f"  [SAVED] {manifest_path.name}")

    print("\nNegative sampling complete. Ready for feature engineering.")
    return sampling_manifest


if __name__ == "__main__":
    run_negative_sampling_pipeline(random_seed=42)
