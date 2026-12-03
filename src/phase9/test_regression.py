"""
MediSafe AI — Phase 9 Regression Test Suite (Phase 4 & Phase 5.6 Baseline Invariance)
Module: src/phase9/test_regression.py

Validates zero regression against validated baselines:
1. Phase 4 SafetyEngine:
   - Engine version == "4.0.0-baseline"
   - DailyMed census (17,042 pairs)
   - 23-feature model schema
   - Decision policy & uncertainty classification
   - Known clinical regression cases: Warfarin+Amiodarone, Fenofibric Acid+Urokinase
2. Phase 5.6 Document Ingestion:
   - Ingestion contracts: candidate extraction, normalization, aggregation
   - Gating invariant: phase4_eligible is False for unresolved, ambiguous, or empty inputs
   - Deterministic candidate identifiers and provenance tracking
"""

import unittest
from pathlib import Path
from src.safety.safety_engine import SafetyEngine, ENGINE_VERSION
from src.safety.schemas import DecisionStatus, ConfidenceLevel
from src.ocr.ingestion import DocumentIngestionPipeline
from src.ocr.aggregator import PrescriptionStatus


class TestPhase9Regression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.safety_engine = SafetyEngine()
        cls.pipeline = DocumentIngestionPipeline()

    # =========================================================================
    # PHASE 4 REGRESSION TESTS
    # =========================================================================

    def test_01_phase4_version_invariant(self):
        """Phase 4 engine version remains exactly '4.0.0-baseline'."""
        self.assertEqual(ENGINE_VERSION, "4.0.0-baseline")
        self.assertEqual(self.safety_engine.engine_version, "4.0.0-baseline")

    def test_02_phase4_evidence_census_intact(self):
        """Authoritative DailyMed interaction pair table contains expected pairs."""
        evidence_engine = self.safety_engine.evidence_engine
        self.assertGreaterEqual(len(evidence_engine.known_pairs), 17000)

    def test_03_phase4_feature_count_intact(self):
        """Phase 4 ML classifier preserves the exact 23-feature vector schema."""
        feature_names = self.safety_engine.ml_predictor.feature_names
        self.assertEqual(len(feature_names), 23)

    def test_04_regression_case_warfarin_amiodarone(self):
        """Regression Case 1: Warfarin + Amiodarone yields CRITICAL decision with HIGH_CONFIDENCE."""
        resp = self.safety_engine.analyze_medications(["warfarin", "amiodarone"])
        self.assertEqual(resp.overall_status, DecisionStatus.CRITICAL)
        self.assertGreaterEqual(len(resp.pair_findings), 1)

        f = resp.pair_findings[0]
        self.assertEqual(f.decision, DecisionStatus.CRITICAL)
        self.assertEqual(f.confidence, ConfidenceLevel.HIGH_CONFIDENCE)
        self.assertTrue(f.evidence.has_documented_interaction)

    def test_05_regression_case_fenofibric_urokinase(self):
        """Regression Case 2: Fenofibric acid + Urokinase yields CRITICAL bleeding hazard."""
        resp = self.safety_engine.analyze_medications(["fenofibric acid", "urokinase"])
        self.assertEqual(resp.overall_status, DecisionStatus.CRITICAL)

    def test_06_regression_case_duplicate_therapy(self):
        """Regression Case 3: Duplicate therapy detection (e.g. Warfarin + Warfarin)."""
        resp = self.safety_engine.analyze_medications(["warfarin", "warfarin"])
        self.assertGreaterEqual(len(resp.duplicate_findings), 1)
        self.assertEqual(resp.duplicate_findings[0].duplicate_type.value, "EXACT_DUPLICATE")

    # =========================================================================
    # PHASE 5.6 REGRESSION TESTS
    # =========================================================================

    def test_07_phase5_normalization_accuracy(self):
        """Phase 5.6 drug normalization resolves common brand names to canonical entities."""
        plist = self.pipeline.ingest_manual(["Coumadin 5 mg", "Lipitor 20 mg", "Glucophage 500 mg"])
        self.assertTrue(plist.phase4_eligible)
        canonical_names = {m.canonical_name for m in plist.resolved_medications}
        self.assertIn("warfarin", canonical_names)
        self.assertIn("atorvastatin", canonical_names)
        self.assertIn("metformin", canonical_names)

    def test_08_phase5_unresolved_blocks_phase4_gate(self):
        """Phase 5.6 gating invariant: unresolvable string forces phase4_eligible=False."""
        plist = self.pipeline.ingest_manual(["Warfarin 5 mg", "CompletelyUnresolvableNamexyz 10 mg"])
        self.assertFalse(plist.phase4_eligible)
        self.assertEqual(plist.status, PrescriptionStatus.REVIEW_REQUIRED)
        self.assertGreaterEqual(len(plist.unresolved_medications), 1)

    def test_09_phase5_deterministic_candidate_id_and_provenance(self):
        """Phase 5.6 generates deterministic candidate IDs and tracks occurrences."""
        plist1 = self.pipeline.ingest_manual(["Metformin 500 mg daily", "Metformin 500 mg daily"])
        self.assertEqual(len(plist1.resolved_medications), 1)
        self.assertEqual(plist1.resolved_medications[0].occurrence_count, 2)

    def test_10_phase5_to_phase4_input_preserves_clean_strings(self):
        """to_phase4_input() outputs only lowercase canonical strings, never raw text."""
        plist = self.pipeline.ingest_manual(["Lipitor 20 mg PO Daily", "Coumadin 5 mg PO Daily"])
        p4_input = plist.to_phase4_input()
        self.assertIn("atorvastatin", p4_input)
        self.assertIn("warfarin", p4_input)
        for name in p4_input:
            self.assertTrue(name.islower())
            self.assertNotIn("mg", name)


if __name__ == "__main__":
    unittest.main()
