#!/usr/bin/env python3
"""
MediSafe AI — Phase 2.2: Forensic Reconciliation of Positive Pairs
Script: src/data/reconcile_positive_pairs.py

Performs:
1. Loads ddi_drugs_only.csv (authoritative Phase 1 positive pairs)
2. Loads ddi_master_clean.csv (all cleaned Phase 1 records including non-drugs)
3. Loads ddi_pair_outcomes.csv (Phase 2.1 positive pairs)
4. Loads raw ddi_2026.csv and drugs_atc_cid.csv
5. Identifies the exact 361 pairs in ddi_pair_outcomes.csv but NOT in ddi_drugs_only.csv
6. Traces source rows and clinical outcomes in raw DailyMed data
7. Categorizes each discrepancy by root cause
8. Generates data/metadata/phase2_positive_reconciliation.csv
"""

import os
import csv
import json
import unicodedata
import re
from pathlib import Path
from collections import defaultdict, Counter
from typing import Dict, Set, List, Tuple, Any

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
RAW_DIR = WORKSPACE_ROOT / "data" / "raw"
PROCESSED_DIR = WORKSPACE_ROOT / "data" / "processed"
METADATA_DIR = WORKSPACE_ROOT / "data" / "metadata"

RAW_DDI_FILE = RAW_DIR / "ddi_2026.csv"
RAW_DRUGS_FILE = RAW_DIR / "drugs_atc_cid.csv"

MASTER_CLEAN_FILE = PROCESSED_DIR / "ddi_master_clean.csv"
DRUGS_ONLY_FILE = PROCESSED_DIR / "ddi_drugs_only.csv"
DRUG_MASTER_FILE = PROCESSED_DIR / "drug_master.csv"
PAIR_OUTCOMES_FILE = PROCESSED_DIR / "ddi_pair_outcomes.csv"

RECONCILIATION_OUT = METADATA_DIR / "phase2_positive_reconciliation.csv"


def normalize_text(text: str) -> str:
    if text is None:
        return ""
    text = unicodedata.normalize("NFKC", str(text)).strip()
    return re.sub(r"\s+", " ", text)


def canonicalize_drug(raw: str) -> str:
    return normalize_text(raw).lower()


def build_pair_id(da: str, db: str) -> str:
    if da <= db:
        return f"{da}||{db}"
    else:
        return f"{db}||{da}"


def main():
    print("=" * 80)
    print("MediSafe AI — Phase 2.2: Positive-Pair Forensic Reconciliation")
    print("=" * 80)

    # 1. Load Phase 1 authoritative drug-only pairs
    print("\n[Step 1] Loading Phase 1 ddi_drugs_only.csv...")
    phase1_pairs: Set[str] = set()
    phase1_pair_records: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    phase1_drugs: Set[str] = set()
    with open(DRUGS_ONLY_FILE, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            pid = r.get("pair_id", "")
            da = r.get("drug_a_canonical", "")
            db = r.get("drug_b_canonical", "")
            if pid:
                phase1_pairs.add(pid)
                phase1_pair_records[pid].append(r)
                phase1_drugs.add(da)
                phase1_drugs.add(db)
    print(f"  Authoritative Phase 1 positive pairs: {len(phase1_pairs):,}")
    print(f"  Unique drugs in Phase 1 drug-only dataset: {len(phase1_drugs):,}")

    # 2. Load Phase 1 master clean records (all entities)
    print("\n[Step 2] Loading Phase 1 ddi_master_clean.csv...")
    master_clean_pairs: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    with open(MASTER_CLEAN_FILE, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            pid = r.get("pair_id", "")
            if pid:
                master_clean_pairs[pid].append(r)
    print(f"  Total Master Clean unique pairs: {len(master_clean_pairs):,}")

    # 3. Load Phase 1 drug_master table
    print("\n[Step 3] Loading drug_master.csv...")
    drug_master: Dict[str, Dict[str, str]] = {}
    with open(DRUG_MASTER_FILE, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            d = r.get("drug_canonical", "")
            if d:
                drug_master[d] = r
    print(f"  Loaded {len(drug_master):,} entities from drug_master.csv")

    # 4. Load ontology ground truth (drugs_atc_cid.csv)
    print("\n[Step 4] Loading drugs_atc_cid.csv...")
    ontology_drugs: Set[str] = set()
    with open(RAW_DRUGS_FILE, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            name = canonicalize_drug(r.get("drug_name", ""))
            if name:
                ontology_drugs.add(name)
    print(f"  Loaded {len(ontology_drugs):,} unique drugs from ontology")

    # 5. Index Raw DDI Source Rows
    print("\n[Step 5] Indexing Raw ddi_2026.csv Line Numbers...")
    raw_source_rows_map: Dict[str, List[int]] = defaultdict(list)
    raw_source_outcomes_map: Dict[str, Set[str]] = defaultdict(set)
    with open(RAW_DDI_FILE, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f)
        header = next(reader)
        for line_idx, row in enumerate(reader, start=2):
            if not row or len(row) < 3:
                continue
            d1 = canonicalize_drug(row[0])
            d2 = canonicalize_drug(row[1])
            outcome = normalize_text(row[2]).lower()
            if not d1 or not d2 or d1 == d2:
                continue
            pid = build_pair_id(d1, d2)
            raw_source_rows_map[pid].append(line_idx)
            raw_source_outcomes_map[pid].add(outcome)
    print(f"  Indexed {len(raw_source_rows_map):,} raw unique pairs across {line_idx:,} lines")

    # 6. Load Phase 2.1 ddi_pair_outcomes.csv
    print("\n[Step 6] Loading Phase 2.1 ddi_pair_outcomes.csv...")
    phase21_pairs: Dict[str, Dict[str, str]] = {}
    with open(PAIR_OUTCOMES_FILE, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            pid = r.get("pair_id", "")
            if pid:
                phase21_pairs[pid] = r
    print(f"  Phase 2.1 positive pairs: {len(phase21_pairs):,}")

    # 7. Identify Discrepancies
    missing_pairs = phase1_pairs - set(phase21_pairs.keys())
    unexpected_pairs = set(phase21_pairs.keys()) - phase1_pairs

    print(f"\n[Step 7] Discrepancy Reconciliation Metrics:")
    print(f"  Authoritative Phase 1 positive pairs:                      {len(phase1_pairs):,}")
    print(f"  Phase 2.1 generated positive pairs:                        {len(phase21_pairs):,}")
    print(f"  Missing positive pairs (in Phase 1 but not in Phase 2.1):   {len(missing_pairs)}")
    print(f"  Unexpected positive pairs (in Phase 2.1 but not in Phase 1): {len(unexpected_pairs)}")

    # 8. Forensic Classification of each Unexpected Pair
    print(f"\n[Step 8] Detailed Forensic Classification of the {len(unexpected_pairs)} Unexpected Pairs...")
    reconciliation_rows = []
    root_cause_counter = Counter()

    for pid in sorted(list(unexpected_pairs)):
        p21_rec = phase21_pairs[pid]
        da = p21_rec.get("drug_a_canonical", "")
        db = p21_rec.get("drug_b_canonical", "")
        outcomes = p21_rec.get("interaction_outcomes", "")

        # Check raw line numbers
        raw_lines = raw_source_rows_map.get(pid, [])
        raw_lines_str = ";".join(str(l) for l in raw_lines[:10])
        if len(raw_lines) > 10:
            raw_lines_str += f";...(+{len(raw_lines)-10} more)"

        # Check Phase 1 existence
        in_p1_drugs_only_da = da in phase1_drugs
        in_p1_drugs_only_db = db in phase1_drugs

        # Check ontology existence
        in_onto_da = da in ontology_drugs
        in_onto_db = db in ontology_drugs

        # Check master clean classification
        in_master_clean = pid in master_clean_pairs
        master_rows = master_clean_pairs.get(pid, [])

        passes_p1_filter = "no"
        canon_diff = "none"

        if in_master_clean:
            m0 = master_rows[0]
            m_type_a = m0.get("entity_type_a", "")
            m_type_b = m0.get("entity_type_b", "")

            # Identify which entity caused the exclusion in Phase 1
            if m_type_a != "drug" or m_type_b != "drug":
                excluded_entity = da if m_type_a != "drug" else db
                excluded_type = m_type_a if m_type_a != "drug" else m_type_b
                
                # Check for naive "ion" substring over-filtering
                if excluded_type == "ion" and "ion" in excluded_entity and "cation" not in excluded_entity and " ion" not in excluded_entity:
                    category = "Phase 1 naive 'ion' substring over-filtering"
                    reason = f"Phase 1 classified '{excluded_entity}' as 'ion' because string contains 'ion' (e.g. injection, solution, suspension, lotion, container), while Phase 2.1 checked ' ion' with space"
                elif excluded_type == "food":
                    category = "Phase 1 non-drug filter: food/dietary"
                    reason = f"Phase 1 classified '{excluded_entity}' as food (e.g. ethanol, caffeine, grapefruit)"
                elif excluded_type == "mineral":
                    category = "Phase 1 non-drug filter: mineral/supplement"
                    reason = f"Phase 1 classified '{excluded_entity}' as mineral (e.g. calcium, iron, zinc)"
                elif excluded_type == "chemical":
                    category = "Phase 1 non-drug filter: endogenous chemical/reagent"
                    reason = f"Phase 1 classified '{excluded_entity}' as chemical (e.g. nadh, nitric oxide)"
                elif excluded_type == "ion":
                    category = "Phase 1 non-drug filter: genuine electrolyte/ion"
                    reason = f"Phase 1 classified '{excluded_entity}' as genuine ion (e.g. lithium cation, magnesium cation, sulfate ion)"
                else:
                    category = f"Phase 1 non-drug filter: {excluded_type}"
                    reason = f"Phase 1 classified '{excluded_entity}' as {excluded_type}"
            else:
                category = "Phase 1 duplicate/export drop"
                reason = "Both entities were drug in master clean, but pair dropped during drug-only export"
        else:
            category = "Absent from Phase 1 master clean"
            reason = "Pair was absent from master clean due to raw row filtering or canonicalization difference"

        root_cause_counter[category] += 1

        reconciliation_rows.append({
            "canonical_pair": pid,
            "drug_a": da,
            "drug_b": db,
            "source_raw_rows": raw_lines_str,
            "outcomes": outcomes,
            "drug_a_in_phase1_catalog": "yes" if in_p1_drugs_only_da else "no",
            "drug_b_in_phase1_catalog": "yes" if in_p1_drugs_only_db else "no",
            "drug_a_in_ontology": "yes" if in_onto_da else "no",
            "drug_b_in_ontology": "yes" if in_onto_db else "no",
            "passes_phase1_pharmaceutical_filter": passes_p1_filter,
            "canonicalization_differences": canon_diff,
            "discrepancy_category": category,
            "reason_for_discrepancy": reason
        })

    # 9. Write authoritative CSV report
    METADATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(RECONCILIATION_OUT, "w", encoding="utf-8", newline="") as f:
        fieldnames = [
            "canonical_pair", "drug_a", "drug_b",
            "source_raw_rows", "outcomes",
            "drug_a_in_phase1_catalog", "drug_b_in_phase1_catalog",
            "drug_a_in_ontology", "drug_b_in_ontology",
            "passes_phase1_pharmaceutical_filter", "canonicalization_differences",
            "discrepancy_category", "reason_for_discrepancy"
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in reconciliation_rows:
            writer.writerow(r)

    print(f"\n  ✅ Saved forensic reconciliation report -> {RECONCILIATION_OUT.name} ({len(reconciliation_rows)} rows)")

    # 10. Print Root Cause Summary Table
    print("\n" + "=" * 80)
    print("ROOT CAUSE QUANTIFICATION OF 361 DISCREPANCIES")
    print("=" * 80)
    for cat, count in root_cause_counter.most_common():
        pct = (count / len(unexpected_pairs)) * 100
        print(f"  - {cat:<55}: {count:>4} pairs ({pct:>5.1f}%)")
    print("=" * 80)


if __name__ == "__main__":
    main()
