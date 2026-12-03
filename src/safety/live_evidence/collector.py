"""
MediSafe AI — Live Evidence Collector
Module: src/safety/live_evidence/collector.py

Collects multi-source evidence across:
- NLM RxNorm identity normalization.
- FDA openFDA structured labeling.
- Local authoritative 17,042 DailyMed interaction census.
- Phase 3/4 ML inference signals.

CRITICAL SAFETY RULE:
Distinguishes direct documented pair interaction mentions from generic label warnings.
Never treats individual drug-label interaction text as proof of pair interaction
unless the specific co-administered medication is explicitly referenced.
"""

import re
from typing import Dict, List, Set, Optional, Tuple, Any
from datetime import datetime, timezone
import logging

from src.integrations.rxnorm.service import RxNormService
from src.integrations.rxnorm.schemas import RxNormMedication
from src.integrations.openfda.service import OpenFDAService
from src.integrations.openfda.schemas import OpenFDADrugLabel
from src.safety.evidence import EvidenceEngine
from src.safety.schemas import NormalizedDrug, EvidenceStatus
from src.safety.live_evidence.models import (
    LivePairEvidenceStatus,
    LiveEvidenceItem,
    LivePairEvidence,
    MLSignalDetail
)

logger = logging.getLogger("medisafe.live_evidence.collector")


class LiveEvidenceCollector:
    """
    Collector orchestrating NLM RxNorm, FDA openFDA, and local DailyMed census queries.
    """

    def __init__(
        self,
        rxnorm_service: Optional[RxNormService] = None,
        openfda_service: Optional[OpenFDAService] = None,
        evidence_engine: Optional[EvidenceEngine] = None
    ):
        self.rxnorm_service = rxnorm_service or RxNormService()
        self.openfda_service = openfda_service or OpenFDAService()
        self.evidence_engine = evidence_engine or EvidenceEngine()

    def _extract_search_aliases(
        self,
        drug_name: str,
        rxnorm: Optional[RxNormMedication],
        label: Optional[OpenFDADrugLabel]
    ) -> Set[str]:
        """
        Build alias set for a drug including canonical, brand, generic, and ingredient names.
        """
        aliases = {drug_name.lower().strip()}
        if rxnorm:
            if rxnorm.normalized_name:
                aliases.add(rxnorm.normalized_name.lower().strip())
            for ing in rxnorm.ingredient_names:
                aliases.add(ing.lower().strip())
            for cand in rxnorm.candidates:
                aliases.add(cand.name.lower().strip())

        if label:
            if label.generic_name:
                aliases.add(label.generic_name.lower().strip())
            if label.brand_name:
                aliases.add(label.brand_name.lower().strip())
            for ing in label.active_ingredients:
                aliases.add(ing.lower().strip())

        # Discard generic noise terms that could match falsely
        noise_terms = {"tablet", "capsule", "injection", "oral", "solution", "mg", "ml", "usp", "hcl", "sodium"}
        return {a for a in aliases if len(a) > 2 and a not in noise_terms}

    def _check_text_mention(self, text_list: List[str], target_aliases: Set[str]) -> List[str]:
        """
        Search text excerpts for explicit mentions of target drug aliases using word boundaries.
        Returns matching excerpts.
        """
        matches = []
        for text in text_list:
            lower_text = text.lower()
            for alias in target_aliases:
                # Word boundary match to prevent substring false-positives
                pattern = r"\b" + re.escape(alias) + r"\b"
                if re.search(pattern, lower_text):
                    matches.append(text)
                    break
        return matches

    def collect_pair_evidence(
        self,
        drug_a_name: str,
        drug_b_name: str,
        label_a: Optional[OpenFDADrugLabel],
        label_b: Optional[OpenFDADrugLabel],
        rxnorm_a: Optional[RxNormMedication],
        rxnorm_b: Optional[RxNormMedication],
        ml_prediction: Optional[Any] = None
    ) -> LivePairEvidence:
        """
        Analyze multi-source evidence for an isolated pair of medications.
        """
        da_canon = drug_a_name.lower().strip()
        db_canon = drug_b_name.lower().strip()
        da, db = (da_canon, db_canon) if da_canon < db_canon else (db_canon, da_canon)
        pair_id = f"{da}||{db}"
        now_iso = datetime.now(timezone.utc).isoformat()

        # 1. Authoritative Local DailyMed Census Lookup
        norm_a = NormalizedDrug(raw_name=da, canonical_name=da, is_ontology_mapped=True)
        norm_b = NormalizedDrug(raw_name=db, canonical_name=db, is_ontology_mapped=True)
        local_evidence = self.evidence_engine.lookup_evidence(norm_a, norm_b)
        
        local_ddi_present = (local_evidence.evidence_status == EvidenceStatus.KNOWN_DOCUMENTED_INTERACTION)
        local_outcomes = list(local_evidence.interaction_outcomes) if local_ddi_present else []

        # 2. Extract search aliases
        aliases_a = self._extract_search_aliases(da, rxnorm_a, label_a)
        aliases_b = self._extract_search_aliases(db, rxnorm_b, label_b)

        # 3. Analyze FDA openFDA labels for direct pair evidence
        fda_items: List[LiveEvidenceItem] = []
        direct_pair_found = False
        a_mentions_interactions = False
        b_mentions_interactions = False

        if label_a and label_a.status == "LIVE_EVIDENCE_FOUND":
            if label_a.drug_interactions:
                a_mentions_interactions = True
                direct_matches = self._check_text_mention(label_a.drug_interactions, aliases_b)
                for match in direct_matches:
                    direct_pair_found = True
                    fda_items.append(LiveEvidenceItem(
                        source="FDA_OPENFDA",
                        source_type="STRUCTURED_PRODUCT_LABEL",
                        medication=da,
                        evidence_type="DRUG_INTERACTION",
                        title=f"{da.title()} Label Interaction with {db.title()}",
                        summary=match,
                        source_identifier=label_a.set_id,
                        source_url=label_a.source_url,
                        retrieved_at=label_a.retrieved_at,
                        stale=label_a.stale
                    ))

            # Also check boxed warnings for explicit mention
            if label_a.boxed_warnings:
                direct_bw = self._check_text_mention(label_a.boxed_warnings, aliases_b)
                for bw in direct_bw:
                    direct_pair_found = True
                    fda_items.append(LiveEvidenceItem(
                        source="FDA_OPENFDA",
                        source_type="STRUCTURED_PRODUCT_LABEL",
                        medication=da,
                        evidence_type="BOXED_WARNING",
                        title=f"{da.title()} Boxed Warning referencing {db.title()}",
                        summary=bw,
                        source_identifier=label_a.set_id,
                        source_url=label_a.source_url,
                        retrieved_at=label_a.retrieved_at,
                        stale=label_a.stale
                    ))

        if label_b and label_b.status == "LIVE_EVIDENCE_FOUND":
            if label_b.drug_interactions:
                b_mentions_interactions = True
                direct_matches_b = self._check_text_mention(label_b.drug_interactions, aliases_a)
                for match in direct_matches_b:
                    direct_pair_found = True
                    fda_items.append(LiveEvidenceItem(
                        source="FDA_OPENFDA",
                        source_type="STRUCTURED_PRODUCT_LABEL",
                        medication=db,
                        evidence_type="DRUG_INTERACTION",
                        title=f"{db.title()} Label Interaction with {da.title()}",
                        summary=match,
                        source_identifier=label_b.set_id,
                        source_url=label_b.source_url,
                        retrieved_at=label_b.retrieved_at,
                        stale=label_b.stale
                    ))

            if label_b.boxed_warnings:
                direct_bw_b = self._check_text_mention(label_b.boxed_warnings, aliases_a)
                for bw in direct_bw_b:
                    direct_pair_found = True
                    fda_items.append(LiveEvidenceItem(
                        source="FDA_OPENFDA",
                        source_type="STRUCTURED_PRODUCT_LABEL",
                        medication=db,
                        evidence_type="BOXED_WARNING",
                        title=f"{db.title()} Boxed Warning referencing {da.title()}",
                        summary=bw,
                        source_identifier=label_b.set_id,
                        source_url=label_b.source_url,
                        retrieved_at=label_b.retrieved_at,
                        stale=label_b.stale
                    ))

        # 4. Classify Pair Evidence Status
        labels_available = (
            label_a is not None and label_a.status == "LIVE_EVIDENCE_FOUND" and
            label_b is not None and label_b.status == "LIVE_EVIDENCE_FOUND"
        )

        if direct_pair_found:
            pair_status = LivePairEvidenceStatus.DIRECT_PAIR_INTERACTION_FOUND
        elif local_ddi_present:
            pair_status = LivePairEvidenceStatus.LOCAL_AUTHORITATIVE_INTERACTION_FOUND
        elif a_mentions_interactions and not b_mentions_interactions:
            pair_status = LivePairEvidenceStatus.DRUG_A_INTERACTIONS_MENTIONED
        elif b_mentions_interactions and not a_mentions_interactions:
            pair_status = LivePairEvidenceStatus.DRUG_B_INTERACTIONS_MENTIONED
        elif labels_available:
            pair_status = LivePairEvidenceStatus.BOTH_LABELS_RETRIEVED_NO_DIRECT_EVIDENCE
        elif not label_a or label_a.status != "LIVE_EVIDENCE_FOUND" or not label_b or label_b.status != "LIVE_EVIDENCE_FOUND":
            pair_status = LivePairEvidenceStatus.LABELS_UNAVAILABLE
        else:
            pair_status = LivePairEvidenceStatus.NO_DOCUMENTED_INTERACTION_FOUND

        # 5. Extract ML Signal
        ml_signal = None
        if ml_prediction is not None:
            prob = getattr(ml_prediction, "model_probability", None)
            uncertainty = getattr(ml_prediction, "uncertainty_level", "LOW")
            cold_start = getattr(ml_prediction, "is_cold_start", False)
            ml_signal = MLSignalDetail(
                model_available=True,
                model_probability=prob,
                uncertainty_level=str(uncertainty),
                cold_start=bool(cold_start)
            )

        # 6. Formulate Limitations and Reconciled Summary
        limitations = []
        if not labels_available:
            limitations.append("One or both drug product labels were unavailable from openFDA.")
        if label_a and label_a.stale:
            limitations.append(f"Cached FDA label for {da.title()} is stale.")
        if label_b and label_b.stale:
            limitations.append(f"Cached FDA label for {db.title()} is stale.")

        summary_parts = []
        if local_ddi_present:
            summary_parts.append(f"Authoritative DailyMed DDI census documents {len(local_outcomes)} interaction outcome(s).")
        if direct_pair_found:
            summary_parts.append(f"FDA structured labeling explicitly references co-administration interactions between {da.title()} and {db.title()}.")
        elif pair_status == LivePairEvidenceStatus.BOTH_LABELS_RETRIEVED_NO_DIRECT_EVIDENCE:
            summary_parts.append("Both FDA product labels were consulted; no direct pairwise interaction was identified.")
        elif pair_status == LivePairEvidenceStatus.DRUG_A_INTERACTIONS_MENTIONED:
            summary_parts.append(f"{da.title()} label contains general interaction warnings, but does not explicitly reference {db.title()}.")
        elif pair_status == LivePairEvidenceStatus.DRUG_B_INTERACTIONS_MENTIONED:
            summary_parts.append(f"{db.title()} label contains general interaction warnings, but does not explicitly reference {da.title()}.")
        elif pair_status == LivePairEvidenceStatus.LABELS_UNAVAILABLE:
            summary_parts.append("Live FDA labeling evidence temporarily unavailable for one or both medications.")

        reconciliation_summary = " ".join(summary_parts)

        return LivePairEvidence(
            pair_id=pair_id,
            drug_a=da,
            drug_b=db,
            pair_evidence_status=pair_status,
            direct_evidence_found=direct_pair_found,
            local_ddi_present=local_ddi_present,
            local_ddi_outcomes=local_outcomes,
            fda_evidence_items=fda_items,
            ml_signal=ml_signal,
            reconciliation_summary=reconciliation_summary,
            limitations=limitations
        )
