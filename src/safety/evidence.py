"""
MediSafe AI — Known Interaction Evidence Engine
Module: src/safety/evidence.py

Provides authoritative lookup against the FDA DailyMed interaction census
(data/processed/ddi_pair_outcomes.csv, 17,042 unique canonical pairs).

Safety Contract:
- "No documented interaction found in current evidence set" MUST NEVER be reported as "Safe" or "No interaction".
- If either entity is unmapped or unknown in the master ontology, returns INSUFFICIENT_EVIDENCE_UNRESOLVED.
- For known interactions, exposes exact FDA DailyMed clinical interaction outcome phrases.
- Does not invent clinical severity classifications not present in authoritative sources.
"""

import csv
from pathlib import Path
from typing import Dict, List, Optional, Any

from src.safety.schemas import (
    EvidenceFinding,
    EvidenceStatus,
    NormalizedDrug
)


class EvidenceEngine:
    """
    Authoritative evidence retrieval engine.
    Ingests data/processed/ddi_pair_outcomes.csv to provide deterministic evidence status.
    """

    def __init__(self, outcomes_csv_path: Optional[Path] = None):
        if outcomes_csv_path is None:
            workspace_root = Path(__file__).resolve().parent.parent.parent
            outcomes_csv_path = workspace_root / "data" / "processed" / "ddi_pair_outcomes.csv"

        self.outcomes_csv_path = Path(outcomes_csv_path)
        self._pair_evidence: Dict[str, Dict[str, Any]] = {}
        self._load_outcomes_corpus()

    def _load_outcomes_corpus(self) -> None:
        """Load 17,042 positive interaction pairs with their specific outcome phrases."""
        if not self.outcomes_csv_path.exists():
            raise FileNotFoundError(
                f"Authoritative pair outcomes file not found at {self.outcomes_csv_path}."
            )

        with open(self.outcomes_csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                pid = row.get("pair_id", "").strip()
                if not pid:
                    continue
                da = row.get("drug_a_canonical", "").strip()
                db = row.get("drug_b_canonical", "").strip()
                out_raw = row.get("interaction_outcomes", "").strip()
                out_list = [o.strip() for o in out_raw.split("|") if o.strip()]
                cnt = int(row.get("interaction_outcome_count", len(out_list)) or len(out_list))

                self._pair_evidence[pid] = {
                    "pair_id": pid,
                    "drug_a_canonical": da,
                    "drug_b_canonical": db,
                    "outcome_count": cnt,
                    "interaction_outcomes": out_list
                }

    def lookup_evidence(
        self,
        drug_a: NormalizedDrug,
        drug_b: NormalizedDrug
    ) -> EvidenceFinding:
        """
        Look up evidence status for a canonical drug pair.
        Requires drug_a.canonical_name < drug_b.canonical_name.
        """
        da = drug_a.canonical_name
        db = drug_b.canonical_name

        if da > db:
            raise ValueError(
                f"Canonical ordering violated in evidence lookup: '{da}' > '{db}'"
            )

        pid = f"{da}||{db}"

        # 1. Check known documented interaction in FDA DailyMed corpus
        if pid in self._pair_evidence:
            record = self._pair_evidence[pid]
            return EvidenceFinding(
                pair_id=pid,
                drug_a_canonical=da,
                drug_b_canonical=db,
                evidence_status=EvidenceStatus.KNOWN_DOCUMENTED_INTERACTION,
                known_interaction=1,
                outcome_count=record["outcome_count"],
                interaction_outcomes=record["interaction_outcomes"],
                source_dataset="FDA DailyMed Structured Product Labels (Phase 1/2.2 authoritative census)"
            )

        # 2. Check if either drug has unmapped/unresolved ontology status
        if not drug_a.is_ontology_mapped or not drug_b.is_ontology_mapped:
            return EvidenceFinding(
                pair_id=pid,
                drug_a_canonical=da,
                drug_b_canonical=db,
                evidence_status=EvidenceStatus.INSUFFICIENT_EVIDENCE_UNRESOLVED,
                known_interaction=0,
                outcome_count=0,
                interaction_outcomes=[],
                source_dataset="FDA DailyMed Structured Product Labels (Incomplete drug ontology coverage)"
            )

        # 3. Known drugs in master ontology with no documented interaction in DailyMed
        return EvidenceFinding(
            pair_id=pid,
            drug_a_canonical=da,
            drug_b_canonical=db,
            evidence_status=EvidenceStatus.NO_DOCUMENTED_INTERACTION_FOUND,
            known_interaction=0,
            outcome_count=0,
            interaction_outcomes=[],
            source_dataset="FDA DailyMed Structured Product Labels (No documented interaction recorded)"
        )
