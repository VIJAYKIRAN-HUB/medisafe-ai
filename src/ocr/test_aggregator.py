"""
MediSafe AI — Prescription Aggregator Test Suite
Script: src/ocr/test_aggregator.py

Implements 24 comprehensive unit tests for PrescriptionAggregator:
1. One resolved medication.
2. Multiple resolved medications.
3. Duplicate medication deduplication.
4. Same drug with different strengths (conflict detection).
5. Same drug with different frequencies (conflict detection).
6. Ambiguous candidate preservation.
7. Unresolved candidate preservation.
8. Mixed resolved + unresolved candidates.
9. Mixed resolved + ambiguous candidates.
10. Empty candidate list handling.
11. Unique pair generation.
12. No self-pairs.
13. No reverse duplicate pairs.
14. Strict canonical pair ordering (drug_a < drug_b).
15. Pair provenance traceability.
16. Medication provenance retention.
17. Structured prescription summary metrics.
18. READY_FOR_SAFETY_ANALYSIS status qualification.
19. PARTIAL_REVIEW status triggering.
20. EMPTY status triggering.
21. Deterministic repeated aggregation.
22. Serialization and deserialization roundtrip.
23. No clinical inference execution.
24. Phase 4 input contract compatibility.
"""

import sys
import unittest
from pathlib import Path

# Add project root to sys.path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from src.ocr.schemas import (
    BoundingBox,
    MedicationCandidate,
    ResolutionStatus
)
from src.ocr.aggregator import (
    PrescriptionStatus,
    MedicationOccurrence,
    ResolvedMedication,
    MedicationPairItem,
    PrescriptionSummary,
    PrescriptionMedicationList,
    PrescriptionAggregator,
    aggregate_candidates
)


def _make_candidate(
    candidate_drug: str,
    canonical_name: str = None,
    status: ResolutionStatus = ResolutionStatus.RESOLVED,
    strength: str = None,
    frequency: str = None,
    page: int = 1,
    bbox: BoundingBox = None,
    ocr_conf: float = 0.95,
    res_conf: float = 1.0,
    pubchem_cid: str = None,
    atc_codes: list = None
) -> MedicationCandidate:
    """Helper to construct MedicationCandidate test instances."""
    cand = MedicationCandidate(
        raw_text=f"{candidate_drug} {strength or ''} {frequency or ''}".strip(),
        candidate_drug=candidate_drug,
        strength=strength,
        frequency=frequency,
        source_page=page,
        source_bbox=bbox or BoundingBox(10, 10, 100, 30),
        ocr_confidence=ocr_conf,
        resolution_confidence=res_conf,
        resolution_status=status,
        canonical_name=canonical_name or (candidate_drug.lower() if status == ResolutionStatus.RESOLVED else None),
        pubchem_cid=pubchem_cid,
        atc_codes=atc_codes or []
    )
    return cand


class TestPrescriptionAggregator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.aggregator = PrescriptionAggregator()

    def test_01_one_resolved_medication(self):
        """Test 1: Single resolved candidate produces 1 unique canonical medication and READY status."""
        c = _make_candidate("Warfarin", "warfarin", strength="5mg", frequency="once daily")
        res = self.aggregator.aggregate_candidates([c])

        self.assertEqual(len(res.resolved_medications), 1)
        self.assertEqual(res.resolved_medications[0].canonical_name, "warfarin")
        self.assertEqual(res.overall_status, PrescriptionStatus.READY_FOR_SAFETY_ANALYSIS)
        self.assertTrue(res.phase4_eligible)
        self.assertTrue(res.resolution_complete)
        self.assertFalse(res.requires_review)

    def test_02_multiple_resolved_medications(self):
        """Test 2: Multiple distinct resolved medications aggregate cleanly."""
        c1 = _make_candidate("Warfarin", "warfarin")
        c2 = _make_candidate("Amiodarone", "amiodarone")
        res = self.aggregator.aggregate_candidates([c1, c2])

        self.assertEqual(len(res.resolved_medications), 2)
        canons = [m.canonical_name for m in res.resolved_medications]
        self.assertEqual(canons, ["amiodarone", "warfarin"])  # Alphabetical
        self.assertEqual(res.overall_status, PrescriptionStatus.READY_FOR_SAFETY_ANALYSIS)
        self.assertTrue(res.phase4_eligible)

    def test_03_duplicate_medication(self):
        """Test 3: Multiple occurrences of same canonical drug are deduplicated while preserving all occurrences."""
        c1 = _make_candidate("Warfarin", "warfarin", strength="5mg", page=1, bbox=BoundingBox(10, 10, 50, 30))
        c2 = _make_candidate("Warfarin Sodium", "warfarin", strength="5mg", page=2, bbox=BoundingBox(10, 100, 50, 120))
        res = self.aggregator.aggregate_candidates([c1, c2])

        self.assertEqual(len(res.resolved_medications), 1)
        med = res.resolved_medications[0]
        self.assertEqual(med.canonical_name, "warfarin")
        self.assertEqual(med.occurrence_count, 2)
        self.assertEqual(len(med.occurrences), 2)
        self.assertEqual(med.occurrences[0].source_page, 1)
        self.assertEqual(med.occurrences[1].source_page, 2)
        self.assertEqual(res.summary.duplicate_occurrence_count, 1)

    def test_04_same_drug_different_strengths(self):
        """Test 4: Same canonical drug with conflicting strengths triggers review and PARTIAL_REVIEW status."""
        c1 = _make_candidate("Warfarin", "warfarin", strength="5mg")
        c2 = _make_candidate("Warfarin", "warfarin", strength="2mg")
        res = self.aggregator.aggregate_candidates([c1, c2])

        self.assertEqual(len(res.resolved_medications), 1)
        med = res.resolved_medications[0]
        self.assertTrue(med.has_strength_conflict)
        self.assertTrue(med.requires_review)
        self.assertIn("conflicting strengths", med.review_reasons[0].lower())
        self.assertEqual(res.overall_status, PrescriptionStatus.PARTIAL_REVIEW)
        self.assertFalse(res.phase4_eligible)
        self.assertTrue(res.requires_review)

    def test_05_same_drug_different_frequencies(self):
        """Test 5: Same canonical drug with conflicting frequencies triggers review and PARTIAL_REVIEW status."""
        c1 = _make_candidate("Metformin", "metformin", strength="500mg", frequency="once daily")
        c2 = _make_candidate("Metformin", "metformin", strength="500mg", frequency="twice daily")
        res = self.aggregator.aggregate_candidates([c1, c2])

        self.assertEqual(len(res.resolved_medications), 1)
        med = res.resolved_medications[0]
        self.assertTrue(med.has_frequency_conflict)
        self.assertTrue(med.requires_review)
        self.assertIn("conflicting frequencies", med.review_reasons[0].lower())
        self.assertEqual(res.overall_status, PrescriptionStatus.PARTIAL_REVIEW)
        self.assertFalse(res.phase4_eligible)

    def test_06_ambiguous_candidate(self):
        """Test 6: Candidate with AMBIGUOUS status is partitioned and blocks whole-regimen clearance."""
        c = _make_candidate("acunistat", status=ResolutionStatus.AMBIGUOUS)
        res = self.aggregator.aggregate_candidates([c])

        self.assertEqual(len(res.resolved_medications), 0)
        self.assertEqual(len(res.ambiguous_medications), 1)
        self.assertEqual(res.overall_status, PrescriptionStatus.PARTIAL_REVIEW)
        self.assertFalse(res.phase4_eligible)
        self.assertTrue(res.requires_review)

    def test_07_unresolved_candidate(self):
        """Test 7: Candidate with UNRESOLVED status is partitioned and blocks whole-regimen clearance."""
        c = _make_candidate("UnknownDrugXYZ", status=ResolutionStatus.UNRESOLVED)
        res = self.aggregator.aggregate_candidates([c])

        self.assertEqual(len(res.resolved_medications), 0)
        self.assertEqual(len(res.unresolved_medications), 1)
        self.assertEqual(res.overall_status, PrescriptionStatus.PARTIAL_REVIEW)
        self.assertFalse(res.phase4_eligible)
        self.assertTrue(res.requires_review)

    def test_08_mixed_resolved_unresolved(self):
        """Test 8: Mixed prescription with 1 resolved and 1 unresolved candidate sets PARTIAL_REVIEW."""
        c1 = _make_candidate("Warfarin", "warfarin")
        c2 = _make_candidate("UnknownDrugXYZ", status=ResolutionStatus.UNRESOLVED)
        res = self.aggregator.aggregate_candidates([c1, c2])

        self.assertEqual(len(res.resolved_medications), 1)
        self.assertEqual(len(res.unresolved_medications), 1)
        self.assertEqual(res.overall_status, PrescriptionStatus.PARTIAL_REVIEW)
        self.assertFalse(res.phase4_eligible)
        self.assertFalse(res.resolution_complete)
        self.assertTrue(res.requires_review)

    def test_09_mixed_resolved_ambiguous(self):
        """Test 9: Mixed prescription with 1 resolved and 1 ambiguous candidate sets PARTIAL_REVIEW."""
        c1 = _make_candidate("Warfarin", "warfarin")
        c2 = _make_candidate("acunistat", status=ResolutionStatus.AMBIGUOUS)
        res = self.aggregator.aggregate_candidates([c1, c2])

        self.assertEqual(len(res.resolved_medications), 1)
        self.assertEqual(len(res.ambiguous_medications), 1)
        self.assertEqual(res.overall_status, PrescriptionStatus.PARTIAL_REVIEW)
        self.assertFalse(res.phase4_eligible)

    def test_10_empty_candidate_list(self):
        """Test 10: Empty candidate input safely returns EMPTY status with review required."""
        res = self.aggregator.aggregate_candidates([])

        self.assertEqual(len(res.resolved_medications), 0)
        self.assertEqual(res.overall_status, PrescriptionStatus.EMPTY)
        self.assertFalse(res.phase4_eligible)
        self.assertFalse(res.resolution_complete)
        self.assertTrue(res.requires_review)
        self.assertEqual(res.summary.total_candidates, 0)

    def test_11_pair_generation(self):
        """Test 11: 3 unique resolved medications produce exactly 3 unique interaction pairs (N*(N-1)/2)."""
        c1 = _make_candidate("Warfarin", "warfarin")
        c2 = _make_candidate("Amiodarone", "amiodarone")
        c3 = _make_candidate("Aspirin", "aspirin")
        res = self.aggregator.aggregate_candidates([c1, c2, c3])

        self.assertEqual(len(res.generated_pairs), 3)
        pair_ids = [p.pair_id for p in res.generated_pairs]
        expected = ["amiodarone||aspirin", "amiodarone||warfarin", "aspirin||warfarin"]
        self.assertEqual(pair_ids, expected)

    def test_12_no_self_pairs(self):
        """Test 12: Zero self-pairs (A-A) are generated."""
        c1 = _make_candidate("Warfarin", "warfarin")
        c2 = _make_candidate("Warfarin", "warfarin")
        res = self.aggregator.aggregate_candidates([c1, c2])

        self.assertEqual(len(res.generated_pairs), 0)

    def test_13_no_reverse_duplicate_pairs(self):
        """Test 13: Zero reverse duplicate pairs (B-A when A-B exists) are generated."""
        c1 = _make_candidate("Warfarin", "warfarin")
        c2 = _make_candidate("Aspirin", "aspirin")
        res = self.aggregator.aggregate_candidates([c1, c2])

        self.assertEqual(len(res.generated_pairs), 1)
        self.assertEqual(res.generated_pairs[0].pair_id, "aspirin||warfarin")

    def test_14_canonical_pair_ordering(self):
        """Test 14: Strict canonical pair ordering (drug_a < drug_b) is maintained across all pairs."""
        c1 = _make_candidate("Metformin", "metformin")
        c2 = _make_candidate("Aspirin", "aspirin")
        c3 = _make_candidate("Lisinopril", "lisinopril")
        c4 = _make_candidate("Warfarin", "warfarin")
        res = self.aggregator.aggregate_candidates([c1, c2, c3, c4])

        for p in res.generated_pairs:
            self.assertLess(p.drug_a_canonical, p.drug_b_canonical)

    def test_15_pair_provenance(self):
        """Test 15: Every generated pair carries traceable source evidence for both drugs."""
        bbox_a = BoundingBox(10, 10, 50, 30)
        bbox_b = BoundingBox(10, 40, 50, 60)
        c1 = _make_candidate("Warfarin", "warfarin", page=1, bbox=bbox_a)
        c2 = _make_candidate("Amiodarone", "amiodarone", page=2, bbox=bbox_b)
        res = self.aggregator.aggregate_candidates([c1, c2])

        pair = res.generated_pairs[0]
        self.assertEqual(len(pair.drug_a_sources), 1)
        self.assertEqual(len(pair.drug_b_sources), 1)
        # drug_a is amiodarone (page 2)
        self.assertEqual(pair.drug_a_sources[0]["source_page"], 2)
        # drug_b is warfarin (page 1)
        self.assertEqual(pair.drug_b_sources[0]["source_page"], 1)

    def test_16_medication_provenance(self):
        """Test 16: Aggregated resolved medication retains all provenance details from source candidate."""
        bbox = BoundingBox(20, 30, 80, 50)
        c = _make_candidate(
            "Warfarin", "warfarin",
            strength="5mg", frequency="once daily",
            page=3, bbox=bbox, ocr_conf=0.97, res_conf=1.0,
            pubchem_cid="54678486", atc_codes=["B01AA03"]
        )
        res = self.aggregator.aggregate_candidates([c])

        med = res.resolved_medications[0]
        self.assertEqual(med.canonical_name, "warfarin")
        self.assertEqual(med.pubchem_cid, "54678486")
        self.assertEqual(med.atc_codes, ["B01AA03"])
        occ = med.occurrences[0]
        self.assertEqual(occ.source_page, 3)
        self.assertEqual(occ.source_bbox.x_min, 20)
        self.assertEqual(occ.ocr_confidence, 0.97)
        self.assertEqual(occ.resolution_confidence, 1.0)

    def test_17_resolution_summary(self):
        """Test 17: PrescriptionSummary metrics exactly reflect candidate breakdown and pairs."""
        c1 = _make_candidate("Warfarin", "warfarin")
        c2 = _make_candidate("Warfarin", "warfarin")
        c3 = _make_candidate("Aspirin", "aspirin")
        c4 = _make_candidate("acunistat", status=ResolutionStatus.AMBIGUOUS)
        c5 = _make_candidate("UnknownDrugXYZ", status=ResolutionStatus.UNRESOLVED)

        res = self.aggregator.aggregate_candidates([c1, c2, c3, c4, c5])
        s = res.summary

        self.assertEqual(s.total_candidates, 5)
        self.assertEqual(s.resolved_count, 3)
        self.assertEqual(s.unique_canonical_count, 2)
        self.assertEqual(s.duplicate_occurrence_count, 1)
        self.assertEqual(s.ambiguous_count, 1)
        self.assertEqual(s.unresolved_count, 1)
        self.assertEqual(s.generated_pair_count, 1)  # aspirin + warfarin
        self.assertTrue(s.requires_review)
        self.assertFalse(s.phase4_eligible)
        self.assertEqual(s.overall_status, PrescriptionStatus.PARTIAL_REVIEW)

    def test_18_ready_for_safety_analysis_status(self):
        """Test 18: Fully resolved, conflict-free regimen earns READY_FOR_SAFETY_ANALYSIS status."""
        c1 = _make_candidate("Warfarin", "warfarin", strength="5mg")
        c2 = _make_candidate("Aspirin", "aspirin", strength="81mg")
        res = self.aggregator.aggregate_candidates([c1, c2])

        self.assertEqual(res.overall_status, PrescriptionStatus.READY_FOR_SAFETY_ANALYSIS)
        self.assertTrue(res.phase4_eligible)
        self.assertTrue(res.resolution_complete)
        self.assertFalse(res.requires_review)

    def test_19_partial_review_status(self):
        """Test 19: Any unresolved, ambiguous, or conflict condition sets PARTIAL_REVIEW."""
        c1 = _make_candidate("Warfarin", "warfarin")
        c2 = _make_candidate("UnknownXYZ", status=ResolutionStatus.UNRESOLVED)
        res = self.aggregator.aggregate_candidates([c1, c2])

        self.assertEqual(res.overall_status, PrescriptionStatus.PARTIAL_REVIEW)
        self.assertFalse(res.phase4_eligible)

    def test_20_empty_status(self):
        """Test 20: Zero candidates result in EMPTY status and False phase4_eligible."""
        res = self.aggregator.aggregate_candidates([])
        self.assertEqual(res.overall_status, PrescriptionStatus.EMPTY)
        self.assertFalse(res.phase4_eligible)

    def test_21_deterministic_repeated_aggregation(self):
        """Test 21: Repeated aggregation runs yield bit-for-bit identical medication lists and pairs."""
        c1 = _make_candidate("Warfarin", "warfarin", strength="5mg")
        c2 = _make_candidate("Amiodarone", "amiodarone", strength="200mg")
        candidates = [c1, c2]

        results = [self.aggregator.aggregate_candidates(candidates, prescription_id="fixed-id") for _ in range(5)]
        first_dict = results[0].to_dict()
        for sub in results[1:]:
            self.assertEqual(first_dict, sub.to_dict())

    def test_22_serialization_roundtrip(self):
        """Test 22: PrescriptionMedicationList serializes to dict and deserializes with complete fidelity."""
        c1 = _make_candidate("Warfarin", "warfarin", strength="5mg", page=1)
        c2 = _make_candidate("Amiodarone", "amiodarone", strength="200mg", page=2)
        res = self.aggregator.aggregate_candidates([c1, c2])

        d = res.to_dict()
        restored = PrescriptionMedicationList.from_dict(d)

        self.assertEqual(restored.prescription_id, res.prescription_id)
        self.assertEqual(restored.overall_status, res.overall_status)
        self.assertEqual(restored.phase4_eligible, res.phase4_eligible)
        self.assertEqual(len(restored.resolved_medications), len(res.resolved_medications))
        self.assertEqual(len(restored.generated_pairs), len(res.generated_pairs))
        self.assertEqual(restored.summary.total_candidates, res.summary.total_candidates)

    def test_23_no_clinical_inference(self):
        """Test 23: Aggregator strictly does not expose clinical safety decision methods."""
        self.assertFalse(hasattr(self.aggregator, "analyze_interactions"))
        self.assertFalse(hasattr(self.aggregator, "run_model"))
        self.assertFalse(hasattr(self.aggregator, "prescribe"))
        self.assertFalse(hasattr(self.aggregator, "calculate_risk"))

    def test_24_phase4_compatibility(self):
        """Test 24: to_phase4_input() outputs canonical drug list for READY prescriptions and raises on unready."""
        c1 = _make_candidate("Warfarin", "warfarin")
        c2 = _make_candidate("Amiodarone", "amiodarone")
        res_ready = self.aggregator.aggregate_candidates([c1, c2])

        p4_input = res_ready.to_phase4_input()
        self.assertEqual(p4_input, ["amiodarone", "warfarin"])

        # Unready prescription must raise ValueError
        c3 = _make_candidate("UnknownDrugXYZ", status=ResolutionStatus.UNRESOLVED)
        res_unready = self.aggregator.aggregate_candidates([c1, c3])
        with self.assertRaises(ValueError):
            res_unready.to_phase4_input()


if __name__ == "__main__":
    unittest.main()
