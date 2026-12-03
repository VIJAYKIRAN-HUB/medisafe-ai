"""
MediSafe AI — Live Evidence Reconciler Unit Tests
Module: src/safety/live_evidence/test_reconciler.py

Tests 21-28:
21. Local DDI + FDA evidence synthesis
22. Local DDI without FDA evidence
23. FDA direct evidence without local DDI
24. Both local DDI and FDA evidence unavailable
25. ML-only risk signal
26. Cold-start ML signal attenuation
27. Lack of evidence must NEVER produce a "SAFE" status
28. Direct pair evidence vs individual label distinction
"""

import unittest
from datetime import datetime, timezone

from src.safety.live_evidence.models import (
    LivePairEvidence,
    LivePairEvidenceStatus,
    LiveEvidenceItem,
    MLSignalDetail
)
from src.safety.live_evidence.reconciler import LiveEvidenceReconciler
from src.safety.live_evidence.collector import LiveEvidenceCollector
from src.integrations.openfda.schemas import OpenFDADrugLabel


class TestLiveEvidenceReconciliation(unittest.TestCase):

    def setUp(self):
        self.reconciler = LiveEvidenceReconciler()

    # 21. Local DDI + FDA evidence
    def test_21_local_ddi_plus_fda_evidence(self):
        pair = LivePairEvidence(
            pair_id="amiodarone||warfarin",
            drug_a="amiodarone",
            drug_b="warfarin",
            pair_evidence_status=LivePairEvidenceStatus.DIRECT_PAIR_INTERACTION_FOUND,
            direct_evidence_found=True,
            local_ddi_present=True,
            local_ddi_outcomes=["increased risk of bleeding", "elevated inr"],
            fda_evidence_items=[
                LiveEvidenceItem(
                    source="FDA_OPENFDA",
                    source_type="STRUCTURED_PRODUCT_LABEL",
                    medication="warfarin",
                    evidence_type="DRUG_INTERACTION",
                    title="Warfarin Label Interaction with Amiodarone",
                    summary="Concomitant administration with amiodarone increases INR.",
                    retrieved_at=datetime.now(timezone.utc).isoformat()
                )
            ]
        )
        reconciled = self.reconciler.reconcile_pair(pair)
        self.assertIn("LEVEL 1: LOCAL AUTHORITATIVE", reconciled.reconciliation_summary)
        self.assertIn("LEVEL 2: DIRECT FDA LABEL", reconciled.reconciliation_summary)
        self.assertTrue(reconciled.direct_evidence_found)
        self.assertTrue(reconciled.local_ddi_present)

    # 22. Local DDI without FDA
    def test_22_local_ddi_without_fda(self):
        pair = LivePairEvidence(
            pair_id="aspirin||warfarin",
            drug_a="aspirin",
            drug_b="warfarin",
            pair_evidence_status=LivePairEvidenceStatus.LOCAL_AUTHORITATIVE_INTERACTION_FOUND,
            direct_evidence_found=False,
            local_ddi_present=True,
            local_ddi_outcomes=["increased risk of bleeding"]
        )
        reconciled = self.reconciler.reconcile_pair(pair)
        self.assertIn("LEVEL 1: LOCAL AUTHORITATIVE", reconciled.reconciliation_summary)
        self.assertNotIn("LEVEL 2: DIRECT FDA LABEL", reconciled.reconciliation_summary)
        self.assertTrue(reconciled.local_ddi_present)

    # 23. FDA without local DDI
    def test_23_fda_without_local_ddi(self):
        pair = LivePairEvidence(
            pair_id="drugx||drugy",
            drug_a="drugx",
            drug_b="drugy",
            pair_evidence_status=LivePairEvidenceStatus.DIRECT_PAIR_INTERACTION_FOUND,
            direct_evidence_found=True,
            local_ddi_present=False,
            fda_evidence_items=[
                LiveEvidenceItem(
                    source="FDA_OPENFDA",
                    source_type="STRUCTURED_PRODUCT_LABEL",
                    medication="drugx",
                    evidence_type="DRUG_INTERACTION",
                    title="DrugX Label Interaction with DrugY",
                    summary="DrugX inhibits metabolism of DrugY.",
                    retrieved_at=datetime.now(timezone.utc).isoformat()
                )
            ]
        )
        reconciled = self.reconciler.reconcile_pair(pair)
        self.assertNotIn("LEVEL 1: LOCAL AUTHORITATIVE", reconciled.reconciliation_summary)
        self.assertIn("LEVEL 2: DIRECT FDA LABEL", reconciled.reconciliation_summary)
        self.assertTrue(reconciled.direct_evidence_found)

    # 24. Both unavailable
    def test_24_both_unavailable(self):
        pair = LivePairEvidence(
            pair_id="drugx||drugy",
            drug_a="drugx",
            drug_b="drugy",
            pair_evidence_status=LivePairEvidenceStatus.LABELS_UNAVAILABLE,
            direct_evidence_found=False,
            local_ddi_present=False,
            limitations=["One or both drug product labels were unavailable from openFDA."]
        )
        reconciled = self.reconciler.reconcile_pair(pair)
        self.assertIn("CLINICAL CAVEAT", reconciled.reconciliation_summary)
        self.assertIn("does NOT guarantee clinical safety", reconciled.reconciliation_summary)

    # 25. ML-only signal
    def test_25_ml_only_signal(self):
        pair = LivePairEvidence(
            pair_id="drugx||drugy",
            drug_a="drugx",
            drug_b="drugy",
            pair_evidence_status=LivePairEvidenceStatus.NO_DOCUMENTED_INTERACTION_FOUND,
            direct_evidence_found=False,
            local_ddi_present=False,
            ml_signal=MLSignalDetail(
                model_available=True,
                model_probability=0.8842,
                uncertainty_level="LOW",
                cold_start=False
            )
        )
        reconciled = self.reconciler.reconcile_pair(pair)
        self.assertIn("LEVEL 4: ML SIGNAL", reconciled.reconciliation_summary)
        self.assertIn("0.8842", reconciled.reconciliation_summary)

    # 26. Cold-start ML signal
    def test_26_cold_start_ml_signal(self):
        pair = LivePairEvidence(
            pair_id="rare1||rare2",
            drug_a="rare1",
            drug_b="rare2",
            pair_evidence_status=LivePairEvidenceStatus.NO_DOCUMENTED_INTERACTION_FOUND,
            direct_evidence_found=False,
            local_ddi_present=False,
            ml_signal=MLSignalDetail(
                model_available=True,
                model_probability=0.5512,
                uncertainty_level="HIGH_UNCERTAINTY",
                cold_start=True
            )
        )
        reconciled = self.reconciler.reconcile_pair(pair)
        self.assertIn("LEVEL 4: ML UNCERTAINTY", reconciled.reconciliation_summary)
        self.assertIn("Cold-start entity detected", reconciled.reconciliation_summary)

    # 27. No evidence must not become SAFE
    def test_27_no_evidence_must_not_become_safe(self):
        pair = LivePairEvidence(
            pair_id="benign1||benign2",
            drug_a="benign1",
            drug_b="benign2",
            pair_evidence_status=LivePairEvidenceStatus.BOTH_LABELS_RETRIEVED_NO_DIRECT_EVIDENCE,
            direct_evidence_found=False,
            local_ddi_present=False
        )
        reconciled = self.reconciler.reconcile_pair(pair)
        self.assertNotEqual(reconciled.pair_evidence_status, "SAFE")
        self.assertIn("does NOT guarantee clinical safety", reconciled.reconciliation_summary)
        self.assertIn("Attending physician review remains mandatory", reconciled.reconciliation_summary)

    # 28. Direct pair evidence vs individual label distinction
    def test_28_direct_pair_vs_individual_label_distinction(self):
        collector = LiveEvidenceCollector(
            rxnorm_service=MagicMock(),
            openfda_service=MagicMock(),
            evidence_engine=MagicMock()
        )
        # Mock evidence_engine to return NO_DOCUMENTED_INTERACTION
        collector.evidence_engine.lookup_evidence.return_value = MagicMock(
            evidence_status="NO_DOCUMENTED_INTERACTION_FOUND",
            interaction_outcomes=[]
        )

        # Drug A mentions generic interactions, but DOES NOT mention Drug B
        label_a = OpenFDADrugLabel(
            drug_name="atorvastatin",
            status="LIVE_EVIDENCE_FOUND",
            retrieved_at=datetime.now(timezone.utc).isoformat(),
            drug_interactions=["Risk of myopathy increased with CYP3A4 inhibitors (e.g. clarithromycin, itraconazole)."]
        )
        # Drug B (paracetamol) label does not mention atorvastatin
        label_b = OpenFDADrugLabel(
            drug_name="paracetamol",
            status="LIVE_EVIDENCE_FOUND",
            retrieved_at=datetime.now(timezone.utc).isoformat(),
            drug_interactions=["May interact with chronic alcohol ingestion."]
        )

        pair_result = collector.collect_pair_evidence(
            drug_a_name="atorvastatin",
            drug_b_name="paracetamol",
            label_a=label_a,
            label_b=label_b,
            rxnorm_a=None,
            rxnorm_b=None
        )

        # Invariant: Neither label mentions the other -> MUST NOT be DIRECT_PAIR_INTERACTION_FOUND
        self.assertFalse(pair_result.direct_evidence_found)
        self.assertEqual(pair_result.pair_evidence_status, LivePairEvidenceStatus.DRUG_A_INTERACTIONS_MENTIONED)
        self.assertEqual(len(pair_result.fda_evidence_items), 0)


if __name__ == "__main__":
    unittest.main()
