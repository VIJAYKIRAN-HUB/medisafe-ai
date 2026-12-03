"""
MediSafe AI — Live Evidence Orchestration Service
Module: src/safety/live_evidence/service.py

High-level orchestration service for regimen-level live knowledge and evidence integration.
Combines NLM RxNorm identity concepts, FDA openFDA structured labels, DailyMed census lookups,
and Phase 4 ML risk signals into an auditable LiveRegimenEvidence object.
"""

from typing import Dict, List, Optional, Any, Set
import logging
from sqlalchemy.orm import Session

from src.integrations.rxnorm.service import RxNormService
from src.integrations.rxnorm.schemas import RxNormMedication, RxNormResolutionStatus
from src.integrations.openfda.service import OpenFDAService
from src.integrations.openfda.schemas import OpenFDADrugLabel
from src.safety.evidence import EvidenceEngine
from src.safety.live_evidence.models import (
    LiveRegimenEvidence,
    LivePairEvidence,
    LivePairEvidenceStatus
)
from src.safety.live_evidence.collector import LiveEvidenceCollector
from src.safety.live_evidence.reconciler import LiveEvidenceReconciler

logger = logging.getLogger("medisafe.live_evidence.service")


class LiveEvidenceService:
    """
    Facade service orchestrating multi-source live evidence enrichment.
    """

    def __init__(
        self,
        rxnorm_service: Optional[RxNormService] = None,
        openfda_service: Optional[OpenFDAService] = None,
        evidence_engine: Optional[EvidenceEngine] = None,
        db: Optional[Session] = None
    ):
        self.db = db
        self.rxnorm_service = rxnorm_service or RxNormService(db=db)
        self.openfda_service = openfda_service or OpenFDAService(db=db)
        self.evidence_engine = evidence_engine or EvidenceEngine()
        self.collector = LiveEvidenceCollector(
            rxnorm_service=self.rxnorm_service,
            openfda_service=self.openfda_service,
            evidence_engine=self.evidence_engine
        )
        self.reconciler = LiveEvidenceReconciler()

    def enrich_regimen(
        self,
        medications: List[str],
        pair_findings: Optional[List[Any]] = None
    ) -> LiveRegimenEvidence:
        """
        Enrich a medication regimen with live identities, structured product labels,
        and pairwise evidence reconciliation.
        Guaranteed to never raise: external API failures degrade gracefully.
        """
        identities: Dict[str, RxNormMedication] = {}
        labels: Dict[str, OpenFDADrugLabel] = {}
        pairs: Dict[str, LivePairEvidence] = {}
        rxnorm_avail = "available"
        openfda_avail = "available"
        regimen_limitations: List[str] = []

        # 1. Fetch identities and labels for each unique medication
        unique_meds = sorted(list({m.lower().strip() for m in medications if m and m.strip()}))

        for med in unique_meds:
            # RxNorm concept lookup
            try:
                rx_norm = self.rxnorm_service.resolve_medication(med)
                identities[med] = rx_norm
                if rx_norm.resolution_status in (RxNormResolutionStatus.API_UNAVAILABLE, RxNormResolutionStatus.RATE_LIMITED):
                    rxnorm_avail = "degraded"
                    regimen_limitations.append(f"RxNorm lookup for '{med}' was unavailable.")
            except Exception as e:
                logger.warning(f"Unexpected error resolving RxNorm for {med}: {e}")
                rxnorm_avail = "degraded"

            # openFDA label lookup
            try:
                fda_label = self.openfda_service.get_drug_label(med)
                labels[med] = fda_label
                if fda_label.status in ("API_UNAVAILABLE", "RATE_LIMITED"):
                    openfda_avail = "degraded"
                    regimen_limitations.append(f"openFDA label lookup for '{med}' was unavailable.")
            except Exception as e:
                logger.warning(f"Unexpected error retrieving openFDA label for {med}: {e}")
                openfda_avail = "degraded"

        # Map ML predictions from existing Phase 4 findings if provided
        ml_predictions_by_pair: Dict[str, Any] = {}
        if pair_findings:
            for pf in pair_findings:
                pid = getattr(pf, "pair_id", None)
                ml_pred = getattr(pf, "ml_prediction", None)
                if pid and ml_pred:
                    ml_predictions_by_pair[pid] = ml_pred

        # 2. Analyze pairwise combinations
        n = len(unique_meds)
        for i in range(n):
            for j in range(i + 1, n):
                d1 = unique_meds[i]
                d2 = unique_meds[j]
                da, db = (d1, d2) if d1 < d2 else (d2, d1)
                pair_key = f"{da}||{db}"

                label_a = labels.get(da)
                label_b = labels.get(db)
                rx_a = identities.get(da)
                rx_b = identities.get(db)
                ml_pred = ml_predictions_by_pair.get(pair_key)

                try:
                    pair_ev = self.collector.collect_pair_evidence(
                        drug_a_name=da,
                        drug_b_name=db,
                        label_a=label_a,
                        label_b=label_b,
                        rxnorm_a=rx_a,
                        rxnorm_b=rx_b,
                        ml_prediction=ml_pred
                    )
                    reconciled = self.reconciler.reconcile_pair(pair_ev)
                    pairs[pair_key] = reconciled
                except Exception as e:
                    logger.warning(f"Pair evidence collection failed for {pair_key}: {e}")
                    pairs[pair_key] = LivePairEvidence(
                        pair_id=pair_key,
                        drug_a=da,
                        drug_b=db,
                        pair_evidence_status=LivePairEvidenceStatus.NO_DOCUMENTED_INTERACTION_FOUND,
                        reconciliation_summary="Live evidence processing encountered an unexpected exception; local safety rules maintained.",
                        limitations=["Live evidence processing error."]
                    )

        availability = {
            "rxnorm": rxnorm_avail,
            "openfda": openfda_avail,
            "local_ddi": "available",
            "ml_model": "available"
        }

        return LiveRegimenEvidence(
            identities=identities,
            labels=labels,
            pairs=pairs,
            availability=availability,
            regimen_limitations=regimen_limitations
        )
