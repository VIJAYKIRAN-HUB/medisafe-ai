"""
MediSafe AI — Drug Normalization Layer
Module: src/safety/normalizer.py

Implements deterministic drug name normalization, canonicalization, and pair ordering.
Rules:
1. Strips leading/trailing whitespace and normalizes Unicode (NFKC).
2. Collapses multi-spaces.
3. Lowercases string according to project standard canonicalization.
4. Resolves against authoritative drug master ontology (data/processed/drug_master.csv).
5. Rejects empty names and self-pairs with descriptive ValueErrors.
6. Preserves user-provided original name for clinical display.
7. Produces canonical pair representation with drug_a < drug_b alphabetical order.
"""

import re
import csv
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Set, Any

from src.safety.schemas import NormalizedDrug

# Non-drug entities blocklist established in Phase 1/2
NON_DRUG_TERMS: Set[str] = {
    "ethanol", "caffeine", "d-glucose", "alcohol", "grapefruit", "tobacco",
    "calcium", "iron", "zinc", "copper", "aluminum", "aluminium",
    "lithium cation", "magnesium cation", "sulfate ion", "carbonate ion",
    "nitrate", "potassium alum", "acetate",
    "nadh", "nitric oxide", "hydrochloric acid", "water", "nitrogen",
    "oxygen", "carbon dioxide"
}


def normalize_text(text: Optional[str]) -> str:
    """Normalize unicode and collapse whitespace."""
    if text is None:
        return ""
    text = unicodedata.normalize("NFKC", str(text))
    text = text.strip()
    return re.sub(r"\s+", " ", text)


def canonicalize_drug(raw: str) -> str:
    """Project standard canonical name transformation."""
    return normalize_text(raw).lower()


def is_pharma_drug(canon: str) -> bool:
    """Identify if entity is a pharmaceutical compound rather than food/ion/chemical."""
    c = canon.lower().strip()
    if c in NON_DRUG_TERMS:
        return False
    if "cation" in c or " ion" in c:
        return False
    return True


def parse_atc_codes(atc_str: Optional[str]) -> List[str]:
    """Parse semicolon-separated ATC codes into clean uppercase list."""
    if not atc_str:
        return []
    return [c.strip().upper() for c in atc_str.split(";") if c.strip()]


class DrugNormalizer:
    """
    Deterministic drug normalizer and ontology resolution engine.
    Loads data/processed/drug_master.csv to provide exact CID and ATC lookups.
    """

    def __init__(self, drug_master_path: Optional[Path] = None):
        if drug_master_path is None:
            workspace_root = Path(__file__).resolve().parent.parent.parent
            drug_master_path = workspace_root / "data" / "processed" / "drug_master.csv"
        
        self.drug_master_path = Path(drug_master_path)
        self._canonical_catalog: Dict[str, Dict[str, Any]] = {}
        self._display_name_lookup: Dict[str, str] = {}
        self._load_master_ontology()

    def _load_master_ontology(self) -> None:
        """Load drug master ontology into memory."""
        if not self.drug_master_path.exists():
            raise FileNotFoundError(
                f"Required drug master catalog not found at {self.drug_master_path}."
            )

        with open(self.drug_master_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                canon = row.get("drug_canonical", "").strip()
                if not canon:
                    continue
                disp = row.get("drug_display_name", "").strip() or canon.title()
                cid = row.get("pubchem_cid", "").strip() or None
                atc_raw = row.get("atc_code", "").strip()
                atc_list = parse_atc_codes(atc_raw)
                etype = row.get("entity_type", "drug").strip()
                mstatus = row.get("mapping_status", "unmapped").strip()

                self._canonical_catalog[canon] = {
                    "canonical_name": canon,
                    "display_name": disp,
                    "pubchem_cid": cid,
                    "atc_codes": atc_list,
                    "entity_type": etype,
                    "mapping_status": mstatus,
                    "is_pharma": is_pharma_drug(canon)
                }

                # Alias resolution by display name lowercase
                if disp:
                    self._display_name_lookup[disp.lower()] = canon

    def normalize_drug(self, raw_name: str) -> NormalizedDrug:
        """
        Normalize a raw input drug string into a structured NormalizedDrug entity.
        Raises ValueError if raw_name is empty or whitespace-only.
        """
        cleaned = normalize_text(raw_name)
        if not cleaned:
            raise ValueError("Drug name cannot be empty or whitespace-only.")

        canon = cleaned.lower()

        # Check if matched canonical directly
        if canon in self._canonical_catalog:
            info = self._canonical_catalog[canon]
            return NormalizedDrug(
                raw_name=raw_name,
                canonical_name=info["canonical_name"],
                display_name=info["display_name"],
                pubchem_cid=info["pubchem_cid"],
                atc_codes=info["atc_codes"],
                is_pharma_drug=info["is_pharma"],
                is_ontology_mapped=info["mapping_status"] in ("mapped", "partially_mapped"),
                mapping_status=info["mapping_status"]
            )

        # Check if matched by display name alias (e.g. brand name exact match)
        if canon in self._display_name_lookup:
            target_canon = self._display_name_lookup[canon]
            info = self._canonical_catalog[target_canon]
            return NormalizedDrug(
                raw_name=raw_name,
                canonical_name=info["canonical_name"],
                display_name=info["display_name"],
                pubchem_cid=info["pubchem_cid"],
                atc_codes=info["atc_codes"],
                is_pharma_drug=info["is_pharma"],
                is_ontology_mapped=info["mapping_status"] in ("mapped", "partially_mapped"),
                mapping_status=info["mapping_status"]
            )

        # Unresolved in ontology: preserve canonical lowercase, mark unmapped
        return NormalizedDrug(
            raw_name=raw_name,
            canonical_name=canon,
            display_name=cleaned,
            pubchem_cid=None,
            atc_codes=[],
            is_pharma_drug=is_pharma_drug(canon),
            is_ontology_mapped=False,
            mapping_status="unmapped"
        )

    def normalize_pair(self, drug1: str, drug2: str) -> Tuple[NormalizedDrug, NormalizedDrug, str]:
        """
        Normalize and canonically order a drug pair: (drug_a, drug_b, pair_id)
        where drug_a.canonical_name < drug_b.canonical_name.
        Raises ValueError if either drug is empty or if self-pair is detected.
        """
        norm1 = self.normalize_drug(drug1)
        norm2 = self.normalize_drug(drug2)

        if norm1.canonical_name == norm2.canonical_name:
            raise ValueError(
                f"Self-pair rejected: normalized drug '{norm1.canonical_name}' "
                f"cannot be paired with itself ('{raw_name_1}' vs '{raw_name_2}')."
                .replace("raw_name_1", drug1).replace("raw_name_2", drug2)
            )

        if norm1.canonical_name < norm2.canonical_name:
            da, db = norm1, norm2
        else:
            da, db = norm2, norm1

        pair_id = f"{da.canonical_name}||{db.canonical_name}"
        return da, db, pair_id
