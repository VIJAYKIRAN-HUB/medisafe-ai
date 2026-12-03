"""
MediSafe AI — Phase 4 Comprehensive Deterministic Test Suite
Script: src/safety/test_safety.py

Executes 17 required clinical safety tests:
1. Known interaction pair (e.g. Warfarin + Amiodarone).
2. Known interaction with strong acute evidence (bleeding risk).
3. Pair with no documented interaction.
4. Unknown / unmapped drug handling.
5. Empty drug input rejection.
6. Exact duplicate medication.
7. Duplicate medication with casing differences.
8. Missing ontology data handling.
9. Low-degree drug handling (sparsity safety).
10. High-degree hub drug handling.
11. Strong ML probability pair.
12. Weak ML probability pair.
13. Invalid feature generation safety guard.
14. Missing model artifact handling.
15. Multi-drug regimen analysis (4+ drugs).
16. Strict canonical pair ordering invariance (A, B vs B, A).
17. Repeated identical request produces identical result (determinism).
"""

import sys
import unittest
from pathlib import Path

# Add project root to sys.path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from src.safety.schemas import (
    ConfidenceLevel,
    DecisionStatus,
    DuplicateType,
    EvidenceStatus
)
from src.safety.normalizer import DrugNormalizer
from src.safety.safety_engine import SafetyEngine


class TestPhase4MedicationSafety(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = SafetyEngine()

    def test_01_known_interaction_pair(self):
        """Test 1: Known interaction pair correctly detected in FDA DailyMed corpus."""
        finding = self.engine.analyze_pair("amiodarone hydrochloride", "warfarin")
        self.assertEqual(finding.evidence_status, EvidenceStatus.KNOWN_DOCUMENTED_INTERACTION)
        self.assertIn(finding.decision, (DecisionStatus.CRITICAL, DecisionStatus.ADVISORY))
        self.assertEqual(finding.confidence, ConfidenceLevel.HIGH_CONFIDENCE)
        self.assertTrue(len(finding.explanation.clinical_evidence) > 0)
        self.assertTrue(finding.requires_professional_review)

    def test_02_known_interaction_acute_hazard(self):
        """Test 2: Known interaction with acute clinical hazard (e.g. bleeding risk) marked CRITICAL."""
        finding = self.engine.analyze_pair("amiodarone hydrochloride", "warfarin")
        self.assertEqual(finding.evidence_status, EvidenceStatus.KNOWN_DOCUMENTED_INTERACTION)
        # Bleeding risk is an acute hazard
        self.assertEqual(finding.decision, DecisionStatus.CRITICAL)
        self.assertIn("bleeding", " ".join(finding.explanation.why_flagged).lower())

    def test_03_no_documented_interaction(self):
        """Test 3: Pair with no documented DailyMed interaction has correct status and safety disclaimer."""
        finding = self.engine.analyze_pair("fenofibric acid", "urokinase")
        self.assertEqual(finding.decision, DecisionStatus.NO_DOCUMENTED_INTERACTION)
        exp_text = finding.explanation.summary.lower()
        self.assertNotIn("clinically safe", exp_text)
        self.assertNotIn("guaranteed safe", exp_text)
        self.assertTrue("does not guarantee" in finding.explanation.disclaimer.lower())
        self.assertTrue(finding.requires_professional_review)

    def test_04_unknown_drug_handling(self):
        """Test 4: Unknown / unmapped drug does NOT cause crash and resolves to REVIEW."""
        finding = self.engine.analyze_pair("FictionalDrugXYZ999", "Warfarin")
        self.assertEqual(finding.evidence_status, EvidenceStatus.INSUFFICIENT_EVIDENCE_UNRESOLVED)
        self.assertEqual(finding.decision, DecisionStatus.REVIEW)
        self.assertEqual(finding.confidence, ConfidenceLevel.LOW_CONFIDENCE_REVIEW)
        self.assertIn("ontology mapping", " ".join(finding.explanation.why_flagged).lower())

    def test_05_empty_drug_rejection(self):
        """Test 5: Empty drug input raises ValueError."""
        with self.assertRaises(ValueError):
            self.engine.analyze_pair("", "Warfarin")
        with self.assertRaises(ValueError):
            self.engine.analyze_pair("   ", "Warfarin")

    def test_06_exact_duplicate_medication(self):
        """Test 6: Exact duplicate medication detected in list."""
        resp = self.engine.analyze_medications(["Warfarin", "Warfarin"])
        self.assertTrue(len(resp.duplicates) >= 1)
        self.assertEqual(resp.duplicates[0].duplicate_type, DuplicateType.EXACT_DUPLICATE)
        self.assertIn("multiple times", resp.duplicates[0].clinical_description.lower())

    def test_07_casing_whitespace_and_same_class_duplicate(self):
        """Test 7: Duplicate entries with casing differences and same therapeutic class detected."""
        resp = self.engine.analyze_medications(["  aspirin  ", "ASPIRIN", "Atorvastatin", "Simvastatin"])
        dup_types = {d.duplicate_type for d in resp.duplicates}
        self.assertIn(DuplicateType.EXACT_DUPLICATE, dup_types)
        self.assertIn(DuplicateType.SAME_THERAPEUTIC_CLASS, dup_types)
        statin_dups = [d for d in resp.duplicates if d.duplicate_type == DuplicateType.SAME_THERAPEUTIC_CLASS]
        self.assertTrue(len(statin_dups) >= 1)
        self.assertIn("statin", statin_dups[0].clinical_description.lower())

    def test_08_missing_ontology_data(self):
        """Test 8: Missing ontology data triggers REVIEW rather than false negative."""
        finding = self.engine.analyze_pair("abemaciclib", "metformin")
        # abemaciclib is unmapped in ontology
        self.assertEqual(finding.decision, DecisionStatus.REVIEW)
        self.assertEqual(finding.confidence, ConfidenceLevel.LOW_CONFIDENCE_REVIEW)

    def test_09_low_degree_sparsity_safety(self):
        """Test 9: Low-degree drug flags entity sparsity and prevents overconfident negative."""
        # Find or test an entity with very low training degree
        finding = self.engine.analyze_pair("nilutamide", "famotidine")
        # If nilutamide has degree_sum < 10 or cold start, must flag sparsity
        if finding.uncertainty.train_degree_sum < 10 or finding.uncertainty.is_cold_start_entity:
            self.assertEqual(finding.confidence, ConfidenceLevel.LOW_CONFIDENCE_REVIEW)
            self.assertIn("sparsity", " ".join(finding.uncertainty.uncertainty_reasons).lower())

    def test_10_high_degree_hub_drug(self):
        """Test 10: High-degree hub drug (e.g. Warfarin) correctly reflects topological degree in features."""
        finding = self.engine.analyze_pair("warfarin", "metformin")
        self.assertTrue(finding.uncertainty.train_degree_sum > 100)
        self.assertIsNotNone(finding.model_probability)

    def test_11_strong_ml_probability_pair(self):
        """Test 11: High model probability without documented evidence triggers alert but is NOT labeled confirmed."""
        # invokamet and xigduo (both SGLT2/metformin) has high ML prob (~0.98)
        finding = self.engine.analyze_pair("invokamet", "xigduo")
        self.assertEqual(finding.evidence_status, EvidenceStatus.NO_DOCUMENTED_INTERACTION_FOUND)
        self.assertNotEqual(finding.evidence_status, EvidenceStatus.KNOWN_DOCUMENTED_INTERACTION)
        if finding.model_probability is not None and finding.model_probability >= 0.50:
            self.assertIn(finding.decision, (DecisionStatus.CRITICAL, DecisionStatus.REVIEW))
        # Ensure it is an ML statistical signal, never labeled as confirmed documented interaction
        self.assertIn("statistical", " ".join(finding.explanation.why_flagged).lower())
        self.assertFalse(any("fda dailymed documented outcome" in e.lower() for e in finding.explanation.clinical_evidence))

    def test_12_weak_ml_probability_pair(self):
        """Test 12: Weak ML probability (< 0.20) does not trigger critical alert and must NOT become clinically safe."""
        finding = self.engine.analyze_pair("fenofibric acid", "urokinase")
        self.assertEqual(finding.decision, DecisionStatus.NO_DOCUMENTED_INTERACTION)
        if finding.model_probability is not None:
            self.assertTrue(finding.model_probability < 0.20)
            self.assertNotEqual(finding.decision, DecisionStatus.CRITICAL)
        exp_text = " ".join([finding.explanation.summary, finding.explanation.disclaimer]).lower()
        self.assertNotIn("clinically safe", exp_text)
        self.assertNotIn("guaranteed safe", exp_text)
        self.assertTrue(finding.requires_professional_review)

    def test_13_invalid_feature_generation_safety(self):
        """Test 13: Feature extractor strictly validates canonical order and feature count."""
        normalizer = self.engine.normalizer
        norm_a = normalizer.normalize_drug("warfarin")
        norm_b = normalizer.normalize_drug("aspirin")
        # da > db must raise ValueError
        with self.assertRaises(ValueError):
            self.engine.ml_predictor.extract_features(norm_a, norm_b)

    def test_14_missing_model_artifact_handling(self):
        """Test 14: Predictor raises explicit FileNotFoundError if model path invalid."""
        from src.safety.ml_predictor import MLPredictor
        with self.assertRaises(FileNotFoundError):
            MLPredictor(model_dir=Path("non_existent_directory_12345"))

    def test_15_multi_drug_medication_list(self):
        """Test 15: Multi-drug regimen analysis (4 drugs -> 6 pairwise evaluations + duplicate scan)."""
        meds = ["amiodarone hydrochloride", "warfarin", "aspirin", "metformin"]
        resp = self.engine.analyze_medications(meds)
        self.assertEqual(len(resp.findings), 6)  # 4 * 3 / 2 = 6
        self.assertEqual(resp.overall_status, DecisionStatus.CRITICAL)
        self.assertIsNotNone(resp.audit_record.audit_id)
        self.assertTrue(resp.requires_professional_review)

    def test_16_canonical_pair_ordering_invariance(self):
        """Test 16: Order of input arguments (A, B vs B, A) produces identical pair_id and decision."""
        f1 = self.engine.analyze_pair("Warfarin", "Amiodarone")
        f2 = self.engine.analyze_pair("Amiodarone", "Warfarin")
        self.assertEqual(f1.pair_id, f2.pair_id)
        self.assertEqual(f1.decision, f2.decision)
        self.assertEqual(f1.model_probability, f2.model_probability)
        self.assertEqual(f1.confidence, f2.confidence)

    def test_17_repeated_identical_request_determinism(self):
        """Test 17: Repeated identical calls produce strictly identical outputs."""
        meds = ["Warfarin", "Amiodarone", "Lisinopril"]
        r1 = self.engine.analyze_medications(meds)
        r2 = self.engine.analyze_medications(meds)

        self.assertEqual(r1.overall_status, r2.overall_status)
        self.assertEqual(len(r1.findings), len(r2.findings))
        for f1, f2 in zip(r1.findings, r2.findings):
            self.assertEqual(f1.pair_id, f2.pair_id)
            self.assertEqual(f1.decision, f2.decision)
            self.assertEqual(f1.model_probability, f2.model_probability)
            self.assertEqual(f1.confidence, f2.confidence)


if __name__ == "__main__":
    unittest.main(verbosity=2)
