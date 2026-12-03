#!/usr/bin/env python3
"""
MediSafe AI — Phase 1: Data Cleaning, Canonicalization & ML Data Contract
Script: src/data/clean_phase1_data.py

Performs:
1. Raw dataset mirroring/preservation to data/raw/
2. Drug name cleaning, Unicode normalization, and lowercase canonicalization
3. Interaction outcome label normalization and whitespace stripping
4. Deterministic symmetrical pair canonicalization (pair_id = min(a,b) + "||" + max(a,b))
5. Non-drug entity classification (drug, food, mineral, ion, chemical)
6. Drug ontology enrichment via drugs_atc_cid.csv (PubChem CID + WHO ATC codes)
7. Exact duplicate detection and multi-outcome pair preservation
8. Generation of master clean tables:
   - data/processed/ddi_master_clean.csv
   - data/processed/ddi_drugs_only.csv
   - data/processed/drug_master.csv
   - data/metadata/drug_mapping_conflicts.csv
   - data/metadata/phase1_manifest.json
"""

import os
import re
import csv
import json
import shutil
import hashlib
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Dict, Tuple, List, Set, Any


# ---------------------------------------------------------------------------
# Path Configuration
# ---------------------------------------------------------------------------
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
SOURCE_DIR = WORKSPACE_ROOT / "19685458"
RAW_DIR = WORKSPACE_ROOT / "data" / "raw"
PROCESSED_DIR = WORKSPACE_ROOT / "data" / "processed"
METADATA_DIR = WORKSPACE_ROOT / "data" / "metadata"

RAW_DDI_SRC = SOURCE_DIR / "ddi_2026.csv"
RAW_DRUGS_SRC = SOURCE_DIR / "drugs_atc_cid.csv"

RAW_DDI_FILE = RAW_DIR / "ddi_2026.csv"
RAW_DRUGS_FILE = RAW_DIR / "drugs_atc_cid.csv"

MASTER_CLEAN_OUT = PROCESSED_DIR / "ddi_master_clean.csv"
DRUGS_ONLY_OUT = PROCESSED_DIR / "ddi_drugs_only.csv"
DRUG_MASTER_OUT = PROCESSED_DIR / "drug_master.csv"
CONFLICTS_OUT = METADATA_DIR / "drug_mapping_conflicts.csv"
MANIFEST_OUT = METADATA_DIR / "phase1_manifest.json"


# ---------------------------------------------------------------------------
# Non-Drug Entity Lexicon
# ---------------------------------------------------------------------------
FOOD_TERMS = {
    "ethanol", "caffeine", "d-glucose", "alcohol", "grapefruit", "tobacco"
}

MINERAL_TERMS = {
    "calcium", "iron", "zinc", "copper", "aluminum", "aluminium"
}

ION_TERMS = {
    "lithium cation", "magnesium cation", "sulfate ion", "carbonate ion",
    "nitrate", "potassium alum", "acetate"
}

CHEMICAL_TERMS = {
    "nadh", "nitric oxide", "hydrochloric acid", "water", "nitrogen",
    "oxygen", "carbon dioxide"
}


# ---------------------------------------------------------------------------
# Normalization Functions
# ---------------------------------------------------------------------------
def normalize_text(text: str) -> str:
    """Normalize Unicode, strip surrounding whitespace, and collapse internal whitespace."""
    if text is None:
        return ""
    text = unicodedata.normalize("NFKC", str(text))
    text = text.strip()
    text = re.sub(r"\s+", " ", text)
    return text


def canonicalize_drug_name(raw_name: str) -> str:
    """Produce deterministic canonical matching string for drug names."""
    norm = normalize_text(raw_name)
    return norm.lower()


def canonicalize_interaction_type(raw_interaction: str) -> str:
    """Produce clean standardized clinical outcome label."""
    norm = normalize_text(raw_interaction)
    return norm.lower()


def build_pair_id(drug_a_canon: str, drug_b_canon: str) -> str:
    """Build deterministic, symmetric pair identifier."""
    if drug_a_canon <= drug_b_canon:
        return f"{drug_a_canon}||{drug_b_canon}"
    else:
        return f"{drug_b_canon}||{drug_a_canon}"


def classify_entity(canonical_name: str) -> str:
    """Classify an entity into drug, food, mineral, ion, chemical, or other."""
    c = canonical_name.lower()
    if c in FOOD_TERMS:
        return "food"
    if c in MINERAL_TERMS:
        return "mineral"
    if c in ION_TERMS:
        return "ion"
    if c in CHEMICAL_TERMS:
        return "chemical"
    
    # Pattern heuristics
    if "cation" in c or "ion" in c:
        return "ion"
    
    return "drug"


def compute_file_sha256(filepath: Path) -> str:
    """Compute SHA-256 hash of a file."""
    if not filepath.exists():
        return ""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Main Pipeline Implementation
# ---------------------------------------------------------------------------
def run_phase1_pipeline():
    print("=" * 80)
    print("MediSafe AI — Phase 1: Data Cleaning & Canonicalization Pipeline")
    print("=" * 80)

    # 1. Directory Setup
    for d in [RAW_DIR, PROCESSED_DIR, METADATA_DIR]:
        d.mkdir(parents=True, exist_ok=True)
        print(f"Verified directory: {d}")

    # 2. Raw File Mirroring (Preservation)
    if not RAW_DDI_FILE.exists() and RAW_DDI_SRC.exists():
        print(f"Mirroring raw DDI dataset to {RAW_DDI_FILE}...")
        shutil.copy2(RAW_DDI_SRC, RAW_DDI_FILE)
    if not RAW_DRUGS_FILE.exists() and RAW_DRUGS_SRC.exists():
        print(f"Mirroring raw drug catalog to {RAW_DRUGS_FILE}...")
        shutil.copy2(RAW_DRUGS_SRC, RAW_DRUGS_FILE)

    input_ddi_path = RAW_DDI_FILE if RAW_DDI_FILE.exists() else RAW_DDI_SRC
    input_drugs_path = RAW_DRUGS_FILE if RAW_DRUGS_FILE.exists() else RAW_DRUGS_SRC

    print(f"Using raw DDI file: {input_ddi_path} ({input_ddi_path.stat().st_size:,} bytes)")
    print(f"Using raw Drugs file: {input_drugs_path} ({input_drugs_path.stat().st_size:,} bytes)")

    # 3. Ingest Ontology Grounding Knowledge Base (drugs_atc_cid.csv)
    print("\n--- Ingesting Ontology Grounding Knowledge Base ---")
    ontology_dict: Dict[str, Dict[str, Any]] = {}
    conflicts: List[Dict[str, str]] = []

    with open(input_drugs_path, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            raw_drug = row.get("drug_name", "")
            raw_cid = (row.get("cid", "") or "").strip()
            raw_atc = (row.get("atc_codes", "") or "").strip()

            c_name = canonicalize_drug_name(raw_drug)
            if not c_name:
                continue

            if c_name not in ontology_dict:
                ontology_dict[c_name] = {
                    "drug_canonical": c_name,
                    "drug_display_name": normalize_text(raw_drug),
                    "pubchem_cid": raw_cid,
                    "atc_code": raw_atc,
                    "entity_type": classify_entity(c_name),
                    "aliases": {raw_drug}
                }
            else:
                existing = ontology_dict[c_name]
                existing["aliases"].add(raw_drug)

                # Check for conflicting CIDs or ATCs
                cid_conflict = (existing["pubchem_cid"] and raw_cid and existing["pubchem_cid"] != raw_cid)
                atc_conflict = (existing["atc_code"] and raw_atc and existing["atc_code"] != raw_atc)

                if cid_conflict or atc_conflict:
                    conflicts.append({
                        "drug_canonical": c_name,
                        "existing_cid": existing["pubchem_cid"],
                        "new_cid": raw_cid,
                        "existing_atc": existing["atc_code"],
                        "new_atc": raw_atc,
                        "raw_name": raw_drug
                    })
                
                # Fill missing if newly available
                if not existing["pubchem_cid"] and raw_cid:
                    existing["pubchem_cid"] = raw_cid
                if not existing["atc_code"] and raw_atc:
                    existing["atc_code"] = raw_atc

    print(f"Loaded {len(ontology_dict):,} unique canonical drugs from ontology base.")
    print(f"Detected {len(conflicts)} mapping conflicts across duplicate variants.")

    # Write conflicts file
    with open(CONFLICTS_OUT, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["drug_canonical", "existing_cid", "new_cid", "existing_atc", "new_atc", "raw_name"])
        writer.writeheader()
        for conf in conflicts:
            writer.writerow(conf)
    print(f"Wrote conflicts file -> {CONFLICTS_OUT}")

    # Helper function to get drug metadata
    def get_drug_info(c_name: str, raw_name: str) -> Dict[str, str]:
        if c_name in ontology_dict:
            rec = ontology_dict[c_name]
            cid = rec["pubchem_cid"]
            atc = rec["atc_code"]
            e_type = rec["entity_type"]
            if cid and atc:
                status = "mapped"
            elif cid or atc:
                status = "partially_mapped"
            else:
                status = "unmapped"
            return {"cid": cid, "atc": atc, "entity_type": e_type, "status": status}
        else:
            e_type = classify_entity(c_name)
            return {"cid": "", "atc": "", "entity_type": e_type, "status": "unmapped"}

    # 4. Ingest and Clean DDI Interactions (ddi_2026.csv)
    print("\n--- Ingesting and Cleaning DDI Corpus ---")
    raw_row_count = 0
    all_rows: List[Dict[str, Any]] = []
    unique_pairs: Set[str] = set()
    unique_drugs: Set[str] = set()
    exact_duplicates_count = 0
    seen_exact_records: Set[Tuple[str, str]] = set()
    multi_outcome_tracker: Dict[str, Set[str]] = {}

    with open(input_ddi_path, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f)
        header = next(reader)
        # Expected header: drug 1, drug 2, interaction
        
        for row in reader:
            if not row or len(row) < 3:
                continue
            raw_row_count += 1
            raw_d1, raw_d2, raw_int = row[0], row[1], row[2]

            d1_canon = canonicalize_drug_name(raw_d1)
            d2_canon = canonicalize_drug_name(raw_d2)
            int_canon = canonicalize_interaction_type(raw_int)

            if not d1_canon or not d2_canon or not int_canon:
                continue

            pair_id = build_pair_id(d1_canon, d2_canon)
            unique_pairs.add(pair_id)
            unique_drugs.add(d1_canon)
            unique_drugs.add(d2_canon)

            # Check exact duplicates: same (pair_id, int_canon)
            exact_key = (pair_id, int_canon)
            if exact_key in seen_exact_records:
                exact_duplicates_count += 1
                continue
            seen_exact_records.add(exact_key)

            # Multi-outcome tracking
            if pair_id not in multi_outcome_tracker:
                multi_outcome_tracker[pair_id] = set()
            multi_outcome_tracker[pair_id].add(int_canon)

            # Enrich ontology
            info_a = get_drug_info(d1_canon, raw_d1)
            info_b = get_drug_info(d2_canon, raw_d2)

            all_rows.append({
                "pair_id": pair_id,
                "drug_a_original": raw_d1.strip(),
                "drug_b_original": raw_d2.strip(),
                "drug_a_canonical": d1_canon,
                "drug_b_canonical": d2_canon,
                "interaction_type_original": raw_int.strip(),
                "interaction_type_canonical": int_canon,
                "drug_a_pubchem_cid": info_a["cid"],
                "drug_b_pubchem_cid": info_b["cid"],
                "drug_a_atc": info_a["atc"],
                "drug_b_atc": info_b["atc"],
                "entity_type_a": info_a["entity_type"],
                "entity_type_b": info_b["entity_type"],
                "mapping_status_a": info_a["status"],
                "mapping_status_b": info_b["status"],
                "known_interaction": 1,
                "source_dataset": "DailyMed_2026_FDA"
            })

    cleaned_row_count = len(all_rows)
    multi_outcome_pairs_count = sum(1 for p, outcomes in multi_outcome_tracker.items() if len(outcomes) > 1)

    print(f"Raw interaction rows: {raw_row_count:,}")
    print(f"Exact duplicates dropped: {exact_duplicates_count:,}")
    print(f"Cleaned unique interaction rows: {cleaned_row_count:,}")
    print(f"Unique canonical drug pairs: {len(unique_pairs):,}")
    print(f"Unique canonical drugs in DDI corpus: {len(unique_drugs):,}")
    print(f"Multi-outcome drug pairs: {multi_outcome_pairs_count:,}")

    # 5. Write Master Clean Dataset (ddi_master_clean.csv)
    fieldnames = [
        "pair_id", "drug_a_original", "drug_b_original",
        "drug_a_canonical", "drug_b_canonical",
        "interaction_type_original", "interaction_type_canonical",
        "drug_a_pubchem_cid", "drug_b_pubchem_cid",
        "drug_a_atc", "drug_b_atc",
        "entity_type_a", "entity_type_b",
        "mapping_status_a", "mapping_status_b",
        "known_interaction", "source_dataset"
    ]

    with open(MASTER_CLEAN_OUT, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in all_rows:
            writer.writerow(r)
    print(f"\n✅ Wrote master clean dataset -> {MASTER_CLEAN_OUT} ({len(all_rows):,} rows)")

    # 6. Write Drug-Only Dataset (ddi_drugs_only.csv)
    drug_only_rows = [
        r for r in all_rows
        if r["entity_type_a"] == "drug" and r["entity_type_b"] == "drug"
    ]
    with open(DRUGS_ONLY_OUT, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in drug_only_rows:
            writer.writerow(r)
    print(f"✅ Wrote drug-only dataset -> {DRUGS_ONLY_OUT} ({len(drug_only_rows):,} rows)")

    # 7. Write Drug Master Table (drug_master.csv)
    # Collect all unique drugs across corpus and ontology
    all_master_drugs: Set[str] = set(unique_drugs) | set(ontology_dict.keys())
    drug_master_records: List[Dict[str, str]] = []

    for d in sorted(all_master_drugs):
        if d in ontology_dict:
            rec = ontology_dict[d]
            disp = rec["drug_display_name"]
            cid = rec["pubchem_cid"]
            atc = rec["atc_code"]
            e_type = rec["entity_type"]
            status = "mapped" if (cid and atc) else ("partially_mapped" if (cid or atc) else "unmapped")
        else:
            disp = d.title()
            cid = ""
            atc = ""
            e_type = classify_entity(d)
            status = "unmapped"

        drug_master_records.append({
            "drug_canonical": d,
            "drug_display_name": disp,
            "pubchem_cid": cid,
            "atc_code": atc,
            "entity_type": e_type,
            "mapping_status": status
        })

    with open(DRUG_MASTER_OUT, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "drug_canonical", "drug_display_name", "pubchem_cid",
            "atc_code", "entity_type", "mapping_status"
        ])
        writer.writeheader()
        for r in drug_master_records:
            writer.writerow(r)
    print(f"✅ Wrote drug master catalog -> {DRUG_MASTER_OUT} ({len(drug_master_records):,} drugs)")

    # 8. Generate Phase 1 Manifest
    manifest = {
        "project": "MediSafe AI",
        "phase": "Phase 1: Data Cleaning, Canonicalization & ML Data Contract",
        "timestamp_utc": datetime.utcnow().isoformat() + "Z",
        "raw_sources": {
            "ddi_source_file": str(input_ddi_path.name),
            "ddi_source_sha256": compute_file_sha256(input_ddi_path),
            "ddi_raw_rows": raw_row_count,
            "drugs_source_file": str(input_drugs_path.name),
            "drugs_source_sha256": compute_file_sha256(input_drugs_path),
            "drugs_raw_rows": len(ontology_dict)
        },
        "processed_artifacts": {
            "ddi_master_clean": {
                "file": str(MASTER_CLEAN_OUT.name),
                "row_count": len(all_rows),
                "sha256": compute_file_sha256(MASTER_CLEAN_OUT)
            },
            "ddi_drugs_only": {
                "file": str(DRUGS_ONLY_OUT.name),
                "row_count": len(drug_only_rows),
                "sha256": compute_file_sha256(DRUGS_ONLY_OUT)
            },
            "drug_master": {
                "file": str(DRUG_MASTER_OUT.name),
                "drug_count": len(drug_master_records),
                "sha256": compute_file_sha256(DRUG_MASTER_OUT)
            }
        },
        "statistics": {
            "raw_interaction_rows": raw_row_count,
            "cleaned_interaction_rows": cleaned_row_count,
            "exact_duplicates_removed": exact_duplicates_count,
            "unique_canonical_pairs": len(unique_pairs),
            "unique_canonical_drugs_ddi": len(unique_drugs),
            "multi_outcome_drug_pairs": multi_outcome_pairs_count,
            "drug_only_pairs": len(drug_only_rows),
            "non_drug_involved_pairs": cleaned_row_count - len(drug_only_rows)
        },
        "ml_data_contract": {
            "positive_class": "1 = known/observed interaction in source corpus",
            "negative_class_protocol": "0 = sampled-unobserved pair (NOT clinically safe)",
            "severity_assumption": "Severity levels must NOT be inferred automatically from label presence alone"
        }
    }

    with open(MANIFEST_OUT, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(f"✅ Generated Phase 1 manifest -> {MANIFEST_OUT}")

    print("\nPipeline execution complete. Proceed to validation with validate_phase1_data.py.")


if __name__ == "__main__":
    run_phase1_pipeline()
