"""
MediSafe AI — Drug Normalizer & Resolution Test Suite
Script: src/ocr/test_normalizer.py

Implements 20 comprehensive unit tests for CandidateNormalizer:
1. Exact canonical match (e.g. Warfarin -> warfarin).
2. Case normalization (e.g. wArFaRiN -> warfarin).
3. Whitespace normalization (e.g. "   Warfarin   " -> warfarin).
4. Authoritative alias match (e.g. ABILIFY -> abilify).
5. Known OCR typo handling (e.g. Warfarln -> warfarin).
6. Unknown drug handling (e.g. CompletelyUnknownDrugXYZ -> UNRESOLVED).
7. Ambiguous candidate handling (e.g. acunistat -> AMBIGUOUS between acunistat-30 and acunistat-60).
8. Low-confidence candidate handling (below threshold -> UNRESOLVED).
9. Missing candidate_drug handling (None -> UNRESOLVED, requires_review).
10. Formulation / salt handling (e.g. warfarin sodium preserved; unmapped salt -> REVIEW).
11. PubChem CID enrichment (warfarin -> CID 54678486).
12. ATC code enrichment (warfarin -> ATC B01AA03).
13. Partial mapping representation (e.g. adalimumab with ATC but no CID).
14. OCR confidence preserved untouched.
15. Source spatial and page provenance preserved untouched.
16. Raw OCR text preserved untouched.
17. No clinical interpretation (safety, interaction, dosage, diagnosis).
18. Phase 4 handoff gate contract (unresolved/ambiguous blocks automatic clearance).
19. Deterministic repeated resolution (identical results across runs).
20. Serialization roundtrip fidelity (to_dict / from_dict).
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
    ResolutionStatus,
    ExtractionResult,
    ProcessingStatus
)
from src.ocr.normalizer import CandidateNormalizer, DEFAULT_SIMILARITY_THRESHOLD, DEFAULT_AMBIGUITY_MARGIN


class TestCandidateNormalizer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.normalizer = CandidateNormalizer()

    def test_01_exact_canonical_match(self):
        """Test 1: Exact canonical drug match resolves with status RESOLVED and confidence 1.0."""
        cand = MedicationCandidate(raw_text="Warfarin 5mg", candidate_drug="Warfarin")
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.resolution_status, ResolutionStatus.RESOLVED)
        self.assertEqual(res.canonical_name, "warfarin")
        self.assertEqual(res.display_name, "Warfarin")
        self.assertEqual(res.resolution_confidence, 1.0)
        self.assertFalse(res.requires_review)
        self.assertIsNone(res.review_reason)

    def test_02_case_normalization(self):
        """Test 2: Extreme casing differences normalize to canonical identity."""
        cand = MedicationCandidate(raw_text="wArFaRiN 5mg", candidate_drug="wArFaRiN")
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.resolution_status, ResolutionStatus.RESOLVED)
        self.assertEqual(res.canonical_name, "warfarin")
        self.assertEqual(res.resolution_confidence, 1.0)
        self.assertFalse(res.requires_review)

    def test_03_whitespace_normalization(self):
        """Test 3: Extraneous leading/trailing and intermediate whitespace is normalized."""
        cand = MedicationCandidate(raw_text="  warfarin   sodium  ", candidate_drug="  warfarin   sodium  ")
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.resolution_status, ResolutionStatus.RESOLVED)
        self.assertEqual(res.canonical_name, "warfarin sodium")
        self.assertFalse(res.requires_review)

    def test_04_authoritative_alias_match(self):
        """Test 4: Brand name or display name present in authoritative catalog resolves to canonical drug."""
        cand = MedicationCandidate(raw_text="ABILIFY 10mg", candidate_drug="ABILIFY")
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.resolution_status, ResolutionStatus.RESOLVED)
        self.assertEqual(res.canonical_name, "abilify")
        self.assertGreaterEqual(res.resolution_confidence, 0.98)
        self.assertFalse(res.requires_review)

    def test_05_known_ocr_typo_warfarln(self):
        """Test 5: Known OCR typo 'Warfarln' unambiguously resolves to 'warfarin' within policy margin."""
        cand = MedicationCandidate(raw_text="Warfarln 5mg once daily", candidate_drug="Warfarln")
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.resolution_status, ResolutionStatus.RESOLVED)
        self.assertEqual(res.canonical_name, "warfarin")
        self.assertGreaterEqual(res.resolution_confidence, DEFAULT_SIMILARITY_THRESHOLD)
        self.assertFalse(res.requires_review)

    def test_06_unknown_drug(self):
        """Test 6: Completely unknown drug cannot be resolved and requires clinical review."""
        cand = MedicationCandidate(
            raw_text="CompletelyUnknownDrugXYZ 50mg",
            candidate_drug="CompletelyUnknownDrugXYZ"
        )
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.resolution_status, ResolutionStatus.UNRESOLVED)
        self.assertIsNone(res.canonical_name)
        self.assertEqual(res.resolution_confidence, 0.0)
        self.assertTrue(res.requires_review)
        self.assertIn("minimum authoritative similarity threshold", res.review_reason)

    def test_07_ambiguous_candidate(self):
        """Test 7: Candidate close to multiple ontology entries within margin triggers AMBIGUOUS status."""
        # "acunistat" is equally close to "acunistat-30" and "acunistat-60" in drug_master.csv
        cand = MedicationCandidate(raw_text="acunistat 1 tab", candidate_drug="acunistat")
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.resolution_status, ResolutionStatus.AMBIGUOUS)
        self.assertIsNone(res.canonical_name)
        self.assertTrue(res.requires_review)
        self.assertTrue(len(res.possible_matches) >= 2)
        self.assertTrue(any("acunistat-30" in m for m in res.possible_matches))
        self.assertTrue(any("acunistat-60" in m for m in res.possible_matches))

    def test_08_low_confidence_candidate(self):
        """Test 8: Candidate with low similarity score below threshold resolves to UNRESOLVED."""
        cand = MedicationCandidate(raw_text="Warf987654321 5mg", candidate_drug="Warf987654321")
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.resolution_status, ResolutionStatus.UNRESOLVED)
        self.assertIsNone(res.canonical_name)
        self.assertEqual(res.resolution_confidence, 0.0)
        self.assertTrue(res.requires_review)

    def test_09_missing_candidate_drug(self):
        """Test 9: Candidate without extracted candidate_drug is safely marked UNRESOLVED with review."""
        cand = MedicationCandidate(raw_text="Take 1 tablet every morning", candidate_drug=None)
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.resolution_status, ResolutionStatus.UNRESOLVED)
        self.assertIsNone(res.canonical_name)
        self.assertEqual(res.resolution_confidence, 0.0)
        self.assertTrue(res.requires_review)

    def test_10_formulation_salt_handling(self):
        """Test 10: Specific salts in catalog are preserved; uncataloged salts require human review."""
        # Warfarin sodium is an explicit distinct entity in drug_master.csv
        cand_salt = MedicationCandidate(raw_text="Warfarin Sodium 2mg", candidate_drug="Warfarin Sodium")
        res_salt = self.normalizer.resolve_candidate(cand_salt)
        self.assertEqual(res_salt.resolution_status, ResolutionStatus.RESOLVED)
        self.assertEqual(res_salt.canonical_name, "warfarin sodium")

        # Amoxicillin trihydrate is NOT in catalog -> must not be silently collapsed
        cand_unmapped_salt = MedicationCandidate(
            raw_text="Amoxicillin Trihydrate 500mg",
            candidate_drug="Amoxicillin Trihydrate"
        )
        res_unmapped = self.normalizer.resolve_candidate(cand_unmapped_salt)
        self.assertNotEqual(res_unmapped.resolution_status, ResolutionStatus.RESOLVED)
        self.assertTrue(res_unmapped.requires_review)

    def test_11_pubchem_enrichment(self):
        """Test 11: Authoritative PubChem CID is enriched on resolved candidate."""
        cand = MedicationCandidate(raw_text="Warfarin 5mg", candidate_drug="Warfarin")
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.canonical_name, "warfarin")
        self.assertEqual(res.pubchem_cid, "54678486")

    def test_12_atc_enrichment(self):
        """Test 12: Authoritative WHO ATC code list is enriched on resolved candidate."""
        cand = MedicationCandidate(raw_text="Warfarin 5mg", candidate_drug="Warfarin")
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.canonical_name, "warfarin")
        self.assertIn("B01AA03", res.atc_codes)

    def test_13_partial_mapping(self):
        """Test 13: Partial mappings in ontology (missing CID or ATC) preserve available data without fabrication."""
        # Adalimumab has ATC 'L04AB04' but no CID in drug_master.csv
        cand = MedicationCandidate(raw_text="Adalimumab 40mg injection", candidate_drug="Adalimumab")
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.resolution_status, ResolutionStatus.RESOLVED)
        self.assertEqual(res.canonical_name, "adalimumab")
        self.assertIsNone(res.pubchem_cid)
        self.assertIn("L04AB04", res.atc_codes)

    def test_14_ocr_confidence_preserved(self):
        """Test 14: Visual OCR recognition confidence is strictly preserved and never overwritten."""
        cand = MedicationCandidate(
            raw_text="Warfarln 5mg",
            candidate_drug="Warfarln",
            ocr_confidence=0.912
        )
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.ocr_confidence, 0.912)
        self.assertNotEqual(res.ocr_confidence, res.resolution_confidence)

    def test_15_source_provenance_preserved(self):
        """Test 15: Spatial bounding box and page number provenance are preserved without modification."""
        bbox = BoundingBox(x_min=15.0, y_min=25.0, x_max=120.0, y_max=45.0)
        cand = MedicationCandidate(
            raw_text="Warfarin 5mg",
            candidate_drug="Warfarin",
            source_page=3,
            source_bbox=bbox
        )
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.source_page, 3)
        self.assertIsNotNone(res.source_bbox)
        self.assertEqual(res.source_bbox.x_min, 15.0)
        self.assertEqual(res.source_bbox.y_max, 45.0)

    def test_16_raw_ocr_text_preserved(self):
        """Test 16: Original raw OCR text string remains intact for clinician auditing."""
        original_raw = "Warfarln 5mg tablet oral twice daily"
        cand = MedicationCandidate(raw_text=original_raw, candidate_drug="Warfarln")
        res = self.normalizer.resolve_candidate(cand)

        self.assertEqual(res.raw_text, original_raw)
        self.assertEqual(res.candidate_drug, "Warfarln")

    def test_17_no_clinical_inference(self):
        """Test 17: Normalizer boundary does not expose or execute clinical safety decisions."""
        self.assertFalse(hasattr(self.normalizer, "analyze_interactions"))
        self.assertFalse(hasattr(self.normalizer, "prescribe"))
        self.assertFalse(hasattr(self.normalizer, "diagnose"))
        self.assertFalse(hasattr(self.normalizer, "adjust_dosage"))

    def test_18_phase4_handoff_gate(self):
        """Test 18: Phase 4 handoff gate allows only RESOLVED candidates and blocks ambiguous/unresolved items."""
        cand1 = MedicationCandidate(raw_text="Warfarin 5mg", candidate_drug="Warfarin")
        cand2 = MedicationCandidate(raw_text="Amiodarone 200mg", candidate_drug="amiodarone")
        cand3 = MedicationCandidate(raw_text="UnknownMedXYZ", candidate_drug="UnknownMedXYZ")

        res1 = self.normalizer.resolve_candidate(cand1)
        res2 = self.normalizer.resolve_candidate(cand2)
        res3 = self.normalizer.resolve_candidate(cand3)

        # Regimen with only resolved medications
        eligible, is_all_resolved, blocked = self.normalizer.filter_phase4_eligible([res1, res2])
        self.assertTrue(is_all_resolved)
        self.assertEqual(set(eligible), {"warfarin", "amiodarone"})
        self.assertEqual(len(blocked), 0)

        # Regimen with unresolved medication
        eligible_mixed, is_all_resolved_mixed, blocked_mixed = self.normalizer.filter_phase4_eligible([res1, res3])
        self.assertFalse(is_all_resolved_mixed)
        self.assertEqual(len(eligible_mixed), 1)
        self.assertEqual(len(blocked_mixed), 1)
        self.assertEqual(blocked_mixed[0].candidate_drug, "UnknownMedXYZ")

    def test_19_deterministic_repeated_resolution(self):
        """Test 19: Repeated execution with identical inputs produces identical results."""
        cand = MedicationCandidate(raw_text="Warfarln 5mg", candidate_drug="Warfarln")
        results = [self.normalizer.resolve_candidate(cand) for _ in range(10)]

        first = results[0]
        for subsequent in results[1:]:
            self.assertEqual(first.canonical_name, subsequent.canonical_name)
            self.assertEqual(first.resolution_status, subsequent.resolution_status)
            self.assertEqual(first.resolution_confidence, subsequent.resolution_confidence)
            self.assertEqual(first.pubchem_cid, subsequent.pubchem_cid)
            self.assertEqual(first.atc_codes, subsequent.atc_codes)

    def test_20_serialization_roundtrip(self):
        """Test 20: Resolved candidate serializes to dict and deserializes with complete fidelity."""
        cand = MedicationCandidate(
            raw_text="Warfarin 5mg",
            candidate_drug="Warfarin",
            strength="5mg",
            frequency="once daily",
            ocr_confidence=0.97
        )
        res = self.normalizer.resolve_candidate(cand)
        d = res.to_dict()
        reconstituted = MedicationCandidate.from_dict(d)

        self.assertEqual(reconstituted.canonical_name, res.canonical_name)
        self.assertEqual(reconstituted.display_name, res.display_name)
        self.assertEqual(reconstituted.resolution_status, res.resolution_status)
        self.assertEqual(reconstituted.resolution_confidence, res.resolution_confidence)
        self.assertEqual(reconstituted.pubchem_cid, res.pubchem_cid)
        self.assertEqual(reconstituted.atc_codes, res.atc_codes)
        self.assertEqual(reconstituted.ocr_confidence, res.ocr_confidence)
        self.assertEqual(reconstituted.raw_text, res.raw_text)


if __name__ == "__main__":
    unittest.main()
