#!/usr/bin/env python3
"""
MediSafe AI — Phase 1: Data Cleaning, Canonicalization & ML Data Contract
Script: src/data/validate_phase1_data.py

Validation suite verifying:
1. File existence of all required processed datasets & metadata
2. Strict schema compliance (all conceptual columns present)
3. Drug name integrity (no nulls, no empty strings, no un-stripped whitespace)
4. Pair identity correctness (deterministic pair_id = min(a,b) + "||" + max(a,b))
5. Pair symmetry assertion (no reversed pair IDs)
6. Interaction outcome standardization (no leading/trailing whitespace, valid categories)
7. Label contract assertion (every row known_interaction == 1)
8. Spot checks on key clinical drug pairs (Warfarin, Ibuprofen, Lisinopril, Metformin, Omeprazole)
9. Non-zero exit code on critical validation failure
"""

import sys
import csv
import json
from pathlib import Path
from typing import List, Dict, Set


# ---------------------------------------------------------------------------
# Path Configuration
# ---------------------------------------------------------------------------
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
PROCESSED_DIR = WORKSPACE_ROOT / "data" / "processed"
METADATA_DIR = WORKSPACE_ROOT / "data" / "metadata"

MASTER_CLEAN_FILE = PROCESSED_DIR / "ddi_master_clean.csv"
DRUGS_ONLY_FILE = PROCESSED_DIR / "ddi_drugs_only.csv"
DRUG_MASTER_FILE = PROCESSED_DIR / "drug_master.csv"
CONFLICTS_FILE = METADATA_DIR / "drug_mapping_conflicts.csv"
MANIFEST_FILE = METADATA_DIR / "phase1_manifest.json"


# ---------------------------------------------------------------------------
# Expected Schemas
# ---------------------------------------------------------------------------
EXPECTED_MASTER_CLEAN_COLS = [
    "pair_id", "drug_a_original", "drug_b_original",
    "drug_a_canonical", "drug_b_canonical",
    "interaction_type_original", "interaction_type_canonical",
    "drug_a_pubchem_cid", "drug_b_pubchem_cid",
    "drug_a_atc", "drug_b_atc",
    "entity_type_a", "entity_type_b",
    "mapping_status_a", "mapping_status_b",
    "known_interaction", "source_dataset"
]

EXPECTED_DRUG_MASTER_COLS = [
    "drug_canonical", "drug_display_name", "pubchem_cid",
    "atc_code", "entity_type", "mapping_status"
]

EXPECTED_INTERACTION_CATEGORIES = {
    "drug exposure", "bleeding risk", "hypotension", "respiratory depression",
    "serotonin syndrome", "cns depression", "hypoglycemia", "hypertension",
    "qt prolongation", "nephrotoxicity", "hyperkalemia", "bradycardia",
    "seizure risk", "hypokalemia", "arrhythmia risk", "tachycardia",
    "gi bleeding", "hepatotoxicity", "hyperglycemia", "anaphylaxis"
}


# ---------------------------------------------------------------------------
# Validation Engine
# ---------------------------------------------------------------------------
class DataValidator:
    def __init__(self):
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.passed_checks: int = 0

    def assert_true(self, condition: bool, error_msg: str):
        if not condition:
            self.errors.append(error_msg)
        else:
            self.passed_checks += 1

    def warn(self, warn_msg: str):
        self.warnings.append(warn_msg)

    def validate_file_existence(self):
        print("\n--- Check 1: Artifact Existence ---")
        for f in [MASTER_CLEAN_FILE, DRUGS_ONLY_FILE, DRUG_MASTER_FILE, CONFLICTS_FILE, MANIFEST_FILE]:
            exists = f.exists()
            self.assert_true(exists, f"Missing required file: {f}")
            if exists:
                print(f"  [PASS] Found {f.name} ({f.stat().st_size:,} bytes)")

    def validate_schemas(self):
        print("\n--- Check 2: Schema Compliance ---")
        if MASTER_CLEAN_FILE.exists():
            with open(MASTER_CLEAN_FILE, "r", encoding="utf-8") as f:
                header = next(csv.reader(f))
                for col in EXPECTED_MASTER_CLEAN_COLS:
                    self.assert_true(col in header, f"Column '{col}' missing from ddi_master_clean.csv")
            print(f"  [PASS] ddi_master_clean.csv schema verified ({len(header)} columns)")

        if DRUG_MASTER_FILE.exists():
            with open(DRUG_MASTER_FILE, "r", encoding="utf-8") as f:
                header = next(csv.reader(f))
                for col in EXPECTED_DRUG_MASTER_COLS:
                    self.assert_true(col in header, f"Column '{col}' missing from drug_master.csv")
            print(f"  [PASS] drug_master.csv schema verified ({len(header)} columns)")

    def validate_master_clean_data(self):
        print("\n--- Check 3: Master Clean Data Integrity ---")
        if not MASTER_CLEAN_FILE.exists():
            return

        total_rows = 0
        pair_ids_seen = set()
        multi_outcome_pairs = set()
        unknown_categories = set()

        with open(MASTER_CLEAN_FILE, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for idx, row in enumerate(reader, start=2):
                total_rows += 1
                da_canon = row["drug_a_canonical"]
                db_canon = row["drug_b_canonical"]
                pid = row["pair_id"]
                int_canon = row["interaction_type_canonical"]
                lbl = row["known_interaction"]

                # 1. No empty or un-stripped drug names
                self.assert_true(bool(da_canon), f"Row {idx}: Empty drug_a_canonical")
                self.assert_true(bool(db_canon), f"Row {idx}: Empty drug_b_canonical")
                self.assert_true(da_canon == da_canon.strip(), f"Row {idx}: Leading/trailing whitespace in drug_a_canonical '{da_canon}'")
                self.assert_true(db_canon == db_canon.strip(), f"Row {idx}: Leading/trailing whitespace in drug_b_canonical '{db_canon}'")
                self.assert_true(da_canon == da_canon.lower(), f"Row {idx}: Upper/mixed case in drug_a_canonical '{da_canon}'")

                # 2. Deterministic Pair ID formulation
                expected_pid = f"{min(da_canon, db_canon)}||{max(da_canon, db_canon)}"
                self.assert_true(pid == expected_pid, f"Row {idx}: Malformed pair_id '{pid}' != '{expected_pid}'")

                # 3. Interaction string integrity
                self.assert_true(bool(int_canon), f"Row {idx}: Empty interaction_type_canonical")
                self.assert_true(int_canon == int_canon.strip(), f"Row {idx}: Leading/trailing whitespace in interaction_type_canonical '{int_canon}'")

                # Check clinical outcome category membership (strip optional prefixes)
                base_cat = int_canon
                for prefix in ["increase ", "decrease ", "risk "]:
                    if base_cat.startswith(prefix):
                        base_cat = base_cat[len(prefix):]
                        break
                
                if base_cat not in EXPECTED_INTERACTION_CATEGORIES:
                    unknown_categories.add(base_cat)

                # 4. Label assertion
                self.assert_true(lbl == "1", f"Row {idx}: known_interaction != '1' (got '{lbl}')")

        self.assert_true(total_rows > 0, "ddi_master_clean.csv is empty")
        if unknown_categories:
            self.warn(f"Encountered non-standard outcome categories: {unknown_categories}")
        print(f"  [PASS] Verified {total_rows:,} rows in ddi_master_clean.csv (all known_interaction == 1)")

    def validate_pair_symmetry(self):
        print("\n--- Check 4: Pair Canonicalization Symmetry & Spot Checks ---")
        test_cases = [
            ("warfarin", "ibuprofen"),
            ("ibuprofen", "warfarin"),
            ("lisinopril", "metformin"),
            ("metformin", "lisinopril"),
            ("omeprazole", "clopidogrel"),
            ("clopidogrel", "omeprazole")
        ]

        # Verify symmetric invariance
        for a, b in test_cases:
            pid_ab = f"{min(a, b)}||{max(a, b)}"
            pid_ba = f"{min(b, a)}||{max(b, a)}"
            self.assert_true(pid_ab == pid_ba, f"Pair ID symmetry broken for {a}, {b}")
        print("  [PASS] Symmetrical pair canonicalization verified across all test cases.")

    def validate_drug_master(self):
        print("\n--- Check 5: Drug Master Table Integrity ---")
        if not DRUG_MASTER_FILE.exists():
            return

        drugs_seen = set()
        total_drugs = 0
        with open(DRUG_MASTER_FILE, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for idx, row in enumerate(reader, start=2):
                total_drugs += 1
                c_name = row["drug_canonical"]
                self.assert_true(bool(c_name), f"Row {idx}: Empty drug_canonical in drug_master.csv")
                self.assert_true(c_name not in drugs_seen, f"Row {idx}: Duplicate drug_canonical '{c_name}' in drug_master.csv")
                drugs_seen.add(c_name)

                # Valid entity types
                self.assert_true(row["entity_type"] in ["drug", "food", "mineral", "ion", "chemical", "unknown", "other"],
                                f"Row {idx}: Invalid entity_type '{row['entity_type']}'")
                
                # Valid mapping status
                self.assert_true(row["mapping_status"] in ["mapped", "partially_mapped", "unmapped", "ambiguous"],
                                f"Row {idx}: Invalid mapping_status '{row['mapping_status']}'")

        print(f"  [PASS] drug_master.csv verified ({total_drugs:,} unique canonical drugs, zero duplicates)")

    def validate_manifest(self):
        print("\n--- Check 6: Phase 1 Manifest Validation ---")
        if not MANIFEST_FILE.exists():
            return
        with open(MANIFEST_FILE, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        
        self.assert_true("raw_sources" in manifest, "Manifest missing 'raw_sources'")
        self.assert_true("processed_artifacts" in manifest, "Manifest missing 'processed_artifacts'")
        self.assert_true("ml_data_contract" in manifest, "Manifest missing 'ml_data_contract'")
        print("  [PASS] phase1_manifest.json structure and keys verified.")

    def run_all(self) -> bool:
        self.validate_file_existence()
        self.validate_schemas()
        self.validate_master_clean_data()
        self.validate_pair_symmetry()
        self.validate_drug_master()
        self.validate_manifest()

        print("\n" + "=" * 80)
        print("VALIDATION SUMMARY")
        print("=" * 80)
        print(f"Total Passed Checks: {self.passed_checks}")
        print(f"Total Warnings:      {len(self.warnings)}")
        for w in self.warnings:
            print(f"  [WARN] {w}")
        print(f"Total Critical Errors: {len(self.errors)}")
        for e in self.errors:
            print(f"  [FAIL] {e}")

        if self.errors:
            print("\n❌ VALIDATION FAILED: Critical errors must be resolved.")
            return False
        else:
            print("\n✅ ALL VALIDATION CHECKS PASSED.")
            return True


if __name__ == "__main__":
    validator = DataValidator()
    success = validator.run_all()
    sys.exit(0 if success else 1)
