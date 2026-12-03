"""
MediSafe AI — Live Evidence Reconciler
Module: src/safety/live_evidence/reconciler.py

Reconciles multi-source evidence following a strict clinical precedence hierarchy:
LEVEL 1: Documented interaction in authoritative local 17,042-pair DailyMed DDI evidence.
LEVEL 2: Direct authoritative labeling evidence relevant to the pair (openFDA).
LEVEL 3: Strong individual label warning/contraindication/boxed warning requiring clinician review.
LEVEL 4: Existing Phase 3/4 ML model risk signal.
LEVEL 5: Weak similarity or statistical association.

SAFETY INVARIANTS:
1. No synthetic numerical "clinical truth score".
2. Never overrides strong evidence with weaker or absent evidence.
3. Never converts absence of external API evidence into "Safe".
"""

from typing import Dict, List, Optional, Any
import logging

from src.safety.live_evidence.models import (
    LivePairEvidence,
    LivePairEvidenceStatus,
    LiveEvidenceItem
)

logger = logging.getLogger("medisafe.live_evidence.reconciler")


class LiveEvidenceReconciler:
    """
    Deterministic evidence reconciler synthesizing local DDI, openFDA, RxNorm, and ML signals.
    """

    def reconcile_pair(self, pair_evidence: LivePairEvidence) -> LivePairEvidence:
        """
        Synthesize hierarchical provenance and formulate clinical explanation notes.
        Does not mutate core Phase 4 determinations.
        """
        notes = []
        limitations = list(pair_evidence.limitations)

        # Level 1: Authoritative Local DDI
        if pair_evidence.local_ddi_present:
            notes.append(
                f"[LEVEL 1: LOCAL AUTHORITATIVE] Documented interaction in FDA DailyMed DDI census "
                f"({len(pair_evidence.local_ddi_outcomes)} outcome phrase(s))."
            )

        # Level 2: Direct openFDA Label Evidence
        if pair_evidence.direct_evidence_found:
            count = len(pair_evidence.fda_evidence_items)
            notes.append(
                f"[LEVEL 2: DIRECT FDA LABEL] openFDA structured product label explicitly references "
                f"co-administration interaction ({count} section excerpt(s))."
            )

        # Level 3: Individual Warnings
        if pair_evidence.pair_evidence_status == LivePairEvidenceStatus.DRUG_A_INTERACTIONS_MENTIONED:
            notes.append(
                f"[LEVEL 3: INDIVIDUAL LABEL WARNING] {pair_evidence.drug_a.title()} label contains general interaction "
                f"precautions; specific mention of {pair_evidence.drug_b.title()} was not identified."
            )
        elif pair_evidence.pair_evidence_status == LivePairEvidenceStatus.DRUG_B_INTERACTIONS_MENTIONED:
            notes.append(
                f"[LEVEL 3: INDIVIDUAL LABEL WARNING] {pair_evidence.drug_b.title()} label contains general interaction "
                f"precautions; specific mention of {pair_evidence.drug_a.title()} was not identified."
            )

        # Level 4: ML Risk Signal
        if pair_evidence.ml_signal and pair_evidence.ml_signal.model_available:
            prob = pair_evidence.ml_signal.model_probability
            if prob is not None:
                notes.append(
                    f"[LEVEL 4: ML SIGNAL] HistGradientBoosting interaction model predicted risk probability: {prob:.4f} "
                    f"(Uncertainty: {pair_evidence.ml_signal.uncertainty_level})."
                )
                if pair_evidence.ml_signal.cold_start:
                    notes.append("[LEVEL 4: ML UNCERTAINTY] Cold-start entity detected; ML confidence attenuated.")

        # Absence of Evidence Caveat
        if not pair_evidence.local_ddi_present and not pair_evidence.direct_evidence_found:
            notes.append(
                "[CLINICAL CAVEAT] No documented pairwise interaction was identified across consulted authoritative sources. "
                "This does NOT guarantee clinical safety. Attending physician review remains mandatory."
            )

        reconciled_summary = " ".join(notes)
        pair_evidence.reconciliation_summary = reconciled_summary
        pair_evidence.limitations = limitations
        return pair_evidence
