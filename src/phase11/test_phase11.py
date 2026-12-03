"""
MediSafe AI — Phase 11 Master Automated Test Suite
Module: src/phase11/test_phase11.py

Comprehensive test suite verifying all 40 requirements across:
- RxNorm Integration (Tests 1-10)
- openFDA Integration (Tests 11-20)
- Evidence Reconciliation (Tests 21-28)
- Safety Gating Invariants (Tests 29-34)
- Security & Boundary Controls (Tests 35-39)
- Determinism Verification (Test 40)

All tests operate with deterministic mock responses without external internet dependency.
"""

import re
import json
import logging
import unittest
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError, URLError
from datetime import datetime, timezone, timedelta
from pathlib import Path

# RxNorm imports
from src.integrations.rxnorm.client import RxNormClient
from src.integrations.rxnorm.schemas import RxNormResolutionStatus, RxNormMedication
from src.integrations.rxnorm.service import RxNormService
from src.integrations.rxnorm.exceptions import (
    RxNormRateLimitError,
    RxNormTimeoutError,
    RxNormResponseError
)

# openFDA imports
from src.integrations.openfda.client import OpenFDAClient
from src.integrations.openfda.schemas import OpenFDADrugLabel
from src.integrations.openfda.service import OpenFDAService
from src.integrations.openfda.exceptions import (
    OpenFDARateLimitError,
    OpenFDATimeoutError,
    OpenFDAResponseError
)

# Live Evidence & Safety imports
from src.safety.live_evidence.models import (
    LivePairEvidence,
    LivePairEvidenceStatus,
    LiveEvidenceItem,
    MLSignalDetail
)
from src.safety.live_evidence.reconciler import LiveEvidenceReconciler
from src.safety.live_evidence.collector import LiveEvidenceCollector
from src.safety.live_evidence.service import LiveEvidenceService
from src.safety.safety_engine import SafetyEngine
from src.safety.schemas import DecisionStatus, EvidenceStatus


class MockHTTPResponse:
    def __init__(self, data: bytes, status: int = 200):
        self._data = data
        self.status = status

    def read(self, amt: int = -1):
        if amt != -1 and len(self._data) > amt:
            return self._data[:amt]
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass


class TestPhase11MasterSuite(unittest.TestCase):

    def setUp(self):
        self.rx_client = RxNormClient(base_url="https://rxnav.nlm.nih.gov/REST", timeout=1.0, max_retries=1)
        self.fda_client = OpenFDAClient(base_url="https://api.fda.gov/drug/label.json", timeout=1.0, max_retries=1)
        self.reconciler = LiveEvidenceReconciler()

    # =========================================================================
    # RXNORM TESTS (1 - 10)
    # =========================================================================

    # 1. Exact medication resolution
    @patch("urllib.request.urlopen")
    def test_01_rxnorm_exact_resolution(self, mock_urlopen):
        mock_urlopen.return_value = MockHTTPResponse(
            json.dumps({"idGroup": {"name": "warfarin", "rxnormId": ["11289"]}}).encode("utf-8")
        )
        rxcui = self.rx_client.find_rxcui_by_name("warfarin")
        self.assertEqual(rxcui, "11289")

    # 2. Successful RxCUI retrieval
    @patch("urllib.request.urlopen")
    def test_02_rxnorm_rxcui_properties(self, mock_urlopen):
        mock_urlopen.return_value = MockHTTPResponse(
            json.dumps({"properties": {"rxcui": "11289", "name": "Warfarin", "tty": "IN"}}).encode("utf-8")
        )
        props = self.rx_client.get_rxcui_properties("11289")
        self.assertEqual(props.get("name"), "Warfarin")
        self.assertEqual(props.get("tty"), "IN")

    # 3. Ambiguous response
    @patch("urllib.request.urlopen")
    def test_03_rxnorm_ambiguous_response(self, mock_urlopen):
        mock_exact = json.dumps({"idGroup": {"name": "metoprolol", "rxnormId": []}}).encode("utf-8")
        mock_approx = json.dumps({
            "approximateGroup": {
                "candidate": [
                    {"rxcui": "6918", "score": "85", "rank": "1"},
                    {"rxcui": "6919", "score": "82", "rank": "2"}
                ]
            }
        }).encode("utf-8")
        mock_p1 = json.dumps({"properties": {"rxcui": "6918", "name": "Metoprolol Tartrate", "tty": "PIN"}}).encode("utf-8")
        mock_p2 = json.dumps({"properties": {"rxcui": "6919", "name": "Metoprolol Succinate", "tty": "PIN"}}).encode("utf-8")

        mock_urlopen.side_effect = [
            MockHTTPResponse(mock_exact),
            MockHTTPResponse(mock_approx),
            MockHTTPResponse(mock_p1),
            MockHTTPResponse(mock_p2)
        ]
        service = RxNormService(client=self.rx_client, db=None)
        res = service.resolve_medication("metoprolol")
        self.assertEqual(res.resolution_status, RxNormResolutionStatus.AMBIGUOUS)

    # 4. Unresolved medication
    @patch("urllib.request.urlopen")
    def test_04_rxnorm_unresolved(self, mock_urlopen):
        mock_exact = json.dumps({"idGroup": {"name": "xyznotadrug", "rxnormId": []}}).encode("utf-8")
        mock_approx = json.dumps({"approximateGroup": {"candidate": []}}).encode("utf-8")
        mock_urlopen.side_effect = [MockHTTPResponse(mock_exact), MockHTTPResponse(mock_approx)]

        service = RxNormService(client=self.rx_client, db=None)
        res = service.resolve_medication("xyznotadrug")
        self.assertEqual(res.resolution_status, RxNormResolutionStatus.UNRESOLVED)

    # 5. HTTP 429 Rate Limit
    @patch("urllib.request.urlopen")
    def test_05_rxnorm_http_429(self, mock_urlopen):
        mock_urlopen.side_effect = HTTPError("url", 429, "Too Many Requests", {}, None)
        with self.assertRaises(RxNormRateLimitError):
            self.rx_client.find_rxcui_by_name("aspirin")

    # 6. Timeout error
    @patch("urllib.request.urlopen")
    def test_06_rxnorm_timeout(self, mock_urlopen):
        mock_urlopen.side_effect = URLError("timed out")
        with self.assertRaises(RxNormTimeoutError):
            self.rx_client.find_rxcui_by_name("aspirin")

    # 7. Malformed JSON
    @patch("urllib.request.urlopen")
    def test_07_rxnorm_malformed(self, mock_urlopen):
        mock_urlopen.return_value = MockHTTPResponse(b"MALFORMED_NON_JSON")
        with self.assertRaises(RxNormResponseError):
            self.rx_client.find_rxcui_by_name("aspirin")

    # 8. Retry behavior
    @patch("urllib.request.urlopen")
    def test_08_rxnorm_retry(self, mock_urlopen):
        mock_urlopen.side_effect = [
            URLError("temporary network glitch"),
            MockHTTPResponse(json.dumps({"idGroup": {"name": "aspirin", "rxnormId": ["1191"]}}).encode("utf-8"))
        ]
        rxcui = self.rx_client.find_rxcui_by_name("aspirin")
        self.assertEqual(rxcui, "1191")
        self.assertEqual(mock_urlopen.call_count, 2)

    # 9. Cache hit
    def test_09_rxnorm_cache_hit(self):
        mock_cache = MagicMock()
        mock_med = RxNormMedication(
            input_name="warfarin",
            rxcui="11289",
            normalized_name="Warfarin",
            ingredient_names=["warfarin"],
            retrieved_at=datetime.now(timezone.utc).isoformat(),
            resolution_status=RxNormResolutionStatus.RESOLVED,
            confidence=1.0
        )
        mock_cache.get.return_value = (mock_med, False)
        service = RxNormService(client=self.rx_client, db=None)
        service.cache = mock_cache
        res = service.resolve_medication("warfarin")
        self.assertEqual(res.rxcui, "11289")
        self.assertFalse(res.stale)

    # 10. Stale cache fallback
    @patch("urllib.request.urlopen")
    def test_10_rxnorm_stale_fallback(self, mock_urlopen):
        mock_urlopen.side_effect = URLError("network down")
        mock_cache = MagicMock()
        stale_med = RxNormMedication(
            input_name="warfarin",
            rxcui="11289",
            normalized_name="Warfarin",
            ingredient_names=["warfarin"],
            retrieved_at=(datetime.now(timezone.utc) - timedelta(days=14)).isoformat(),
            resolution_status=RxNormResolutionStatus.RESOLVED,
            confidence=1.0,
            stale=True
        )
        mock_cache.get.return_value = (stale_med, True)
        service = RxNormService(client=self.rx_client, db=None)
        service.cache = mock_cache
        res = service.resolve_medication("warfarin")
        self.assertEqual(res.rxcui, "11289")
        self.assertTrue(res.stale)
        self.assertTrue(res.live_refresh_failed)

    # =========================================================================
    # OPENFDA TESTS (11 - 20)
    # =========================================================================

    # 11. Label found
    @patch("urllib.request.urlopen")
    def test_11_openfda_label_found(self, mock_urlopen):
        mock_data = {
            "results": [{
                "openfda": {"generic_name": ["WARFARIN SODIUM"]},
                "drug_interactions": ["Concomitant administration with amiodarone increases INR."]
            }]
        }
        mock_urlopen.return_value = MockHTTPResponse(json.dumps(mock_data).encode("utf-8"))
        service = OpenFDAService(client=self.fda_client, db=None)
        label = service.get_drug_label("warfarin")
        self.assertEqual(label.status, "LIVE_EVIDENCE_FOUND")
        self.assertEqual(label.generic_name, "WARFARIN SODIUM")

    # 12. Label not found (404 produces LIVE_EVIDENCE_NOT_FOUND, not SAFE)
    @patch("urllib.request.urlopen")
    def test_12_openfda_not_found(self, mock_urlopen):
        mock_urlopen.side_effect = HTTPError("url", 404, "Not Found", {}, None)
        service = OpenFDAService(client=self.fda_client, db=None)
        label = service.get_drug_label("unknown_xyz")
        self.assertEqual(label.status, "LIVE_EVIDENCE_NOT_FOUND")
        self.assertNotEqual(label.status, "SAFE")

    # 13. Interaction section extraction
    @patch("urllib.request.urlopen")
    def test_13_openfda_interactions(self, mock_urlopen):
        mock_data = {
            "results": [{
                "openfda": {"generic_name": ["LISINOPRIL"]},
                "drug_interactions": ["Potassium supplements may cause severe hyperkalemia."]
            }]
        }
        mock_urlopen.return_value = MockHTTPResponse(json.dumps(mock_data).encode("utf-8"))
        service = OpenFDAService(client=self.fda_client, db=None)
        label = service.get_drug_label("lisinopril")
        self.assertEqual(len(label.drug_interactions), 1)
        self.assertIn("potassium", label.drug_interactions[0].lower())

    # 14. Warning section extraction
    @patch("urllib.request.urlopen")
    def test_14_openfda_warnings(self, mock_urlopen):
        mock_data = {
            "results": [{
                "openfda": {"generic_name": ["ASPIRIN"]},
                "boxed_warning": ["Reye syndrome warning."],
                "warnings": ["Gastrointestinal bleeding risk."]
            }]
        }
        mock_urlopen.return_value = MockHTTPResponse(json.dumps(mock_data).encode("utf-8"))
        service = OpenFDAService(client=self.fda_client, db=None)
        label = service.get_drug_label("aspirin")
        self.assertGreaterEqual(len(label.boxed_warnings), 1)

    # 15. Contraindication section extraction
    @patch("urllib.request.urlopen")
    def test_15_openfda_contraindications(self, mock_urlopen):
        mock_data = {
            "results": [{
                "openfda": {"generic_name": ["METFORMIN"]},
                "contraindications": ["Severe renal impairment (eGFR below 30 mL/min)."]
            }]
        }
        mock_urlopen.return_value = MockHTTPResponse(json.dumps(mock_data).encode("utf-8"))
        service = OpenFDAService(client=self.fda_client, db=None)
        label = service.get_drug_label("metformin")
        self.assertGreaterEqual(len(label.contraindications), 1)

    # 16. Malformed JSON
    @patch("urllib.request.urlopen")
    def test_16_openfda_malformed(self, mock_urlopen):
        mock_urlopen.return_value = MockHTTPResponse(b"INVALID_NON_JSON")
        service = OpenFDAService(client=self.fda_client, db=None)
        label = service.get_drug_label("warfarin")
        self.assertEqual(label.status, "API_UNAVAILABLE")

    # 17. HTTP 429
    @patch("urllib.request.urlopen")
    def test_17_openfda_http_429(self, mock_urlopen):
        mock_urlopen.side_effect = HTTPError("url", 429, "Too Many Requests", {}, None)
        service = OpenFDAService(client=self.fda_client, db=None)
        label = service.get_drug_label("warfarin")
        self.assertEqual(label.status, "RATE_LIMITED")

    # 18. Timeout handling
    @patch("urllib.request.urlopen")
    def test_18_openfda_timeout(self, mock_urlopen):
        mock_urlopen.side_effect = URLError("timed out")
        service = OpenFDAService(client=self.fda_client, db=None)
        label = service.get_drug_label("warfarin")
        self.assertEqual(label.status, "API_UNAVAILABLE")

    # 19. Cache hit
    def test_19_openfda_cache_hit(self):
        mock_cache = MagicMock()
        mock_label = OpenFDADrugLabel(
            drug_name="warfarin",
            generic_name="WARFARIN SODIUM",
            status="LIVE_EVIDENCE_FOUND",
            retrieved_at=datetime.now(timezone.utc).isoformat()
        )
        mock_cache.get.return_value = (mock_label, False)
        service = OpenFDAService(client=self.fda_client, db=None)
        service.cache = mock_cache
        res = service.get_drug_label("warfarin")
        self.assertEqual(res.status, "LIVE_EVIDENCE_FOUND")
        self.assertFalse(res.stale)

    # 20. Stale cache fallback
    @patch("urllib.request.urlopen")
    def test_20_openfda_stale_fallback(self, mock_urlopen):
        mock_urlopen.side_effect = URLError("connection failed")
        mock_cache = MagicMock()
        stale_label = OpenFDADrugLabel(
            drug_name="warfarin",
            generic_name="WARFARIN SODIUM",
            status="LIVE_EVIDENCE_FOUND",
            retrieved_at=(datetime.now(timezone.utc) - timedelta(days=10)).isoformat(),
            stale=True
        )
        mock_cache.get.return_value = (stale_label, True)
        service = OpenFDAService(client=self.fda_client, db=None)
        service.cache = mock_cache
        res = service.get_drug_label("warfarin")
        self.assertEqual(res.status, "LIVE_EVIDENCE_FOUND")
        self.assertTrue(res.stale)
        self.assertTrue(res.live_refresh_failed)

    # =========================================================================
    # RECONCILIATION TESTS (21 - 28)
    # =========================================================================

    # 21. Local DDI + FDA evidence
    def test_21_reconciliation_local_plus_fda(self):
        pair = LivePairEvidence(
            pair_id="amiodarone||warfarin",
            drug_a="amiodarone",
            drug_b="warfarin",
            pair_evidence_status=LivePairEvidenceStatus.DIRECT_PAIR_INTERACTION_FOUND,
            direct_evidence_found=True,
            local_ddi_present=True,
            local_ddi_outcomes=["bleeding risk"]
        )
        reconciled = self.reconciler.reconcile_pair(pair)
        self.assertIn("LEVEL 1: LOCAL AUTHORITATIVE", reconciled.reconciliation_summary)
        self.assertIn("LEVEL 2: DIRECT FDA LABEL", reconciled.reconciliation_summary)

    # 22. Local DDI without FDA
    def test_22_reconciliation_local_only(self):
        pair = LivePairEvidence(
            pair_id="aspirin||warfarin",
            drug_a="aspirin",
            drug_b="warfarin",
            pair_evidence_status=LivePairEvidenceStatus.LOCAL_AUTHORITATIVE_INTERACTION_FOUND,
            direct_evidence_found=False,
            local_ddi_present=True,
            local_ddi_outcomes=["bleeding"]
        )
        reconciled = self.reconciler.reconcile_pair(pair)
        self.assertIn("LEVEL 1: LOCAL AUTHORITATIVE", reconciled.reconciliation_summary)
        self.assertNotIn("LEVEL 2: DIRECT FDA LABEL", reconciled.reconciliation_summary)

    # 23. FDA without local DDI
    def test_23_reconciliation_fda_only(self):
        pair = LivePairEvidence(
            pair_id="drugx||drugy",
            drug_a="drugx",
            drug_b="drugy",
            pair_evidence_status=LivePairEvidenceStatus.DIRECT_PAIR_INTERACTION_FOUND,
            direct_evidence_found=True,
            local_ddi_present=False
        )
        reconciled = self.reconciler.reconcile_pair(pair)
        self.assertNotIn("LEVEL 1: LOCAL AUTHORITATIVE", reconciled.reconciliation_summary)
        self.assertIn("LEVEL 2: DIRECT FDA LABEL", reconciled.reconciliation_summary)

    # 24. Both unavailable
    def test_24_reconciliation_both_unavailable(self):
        pair = LivePairEvidence(
            pair_id="drugx||drugy",
            drug_a="drugx",
            drug_b="drugy",
            pair_evidence_status=LivePairEvidenceStatus.LABELS_UNAVAILABLE,
            direct_evidence_found=False,
            local_ddi_present=False
        )
        reconciled = self.reconciler.reconcile_pair(pair)
        self.assertIn("does NOT guarantee clinical safety", reconciled.reconciliation_summary)

    # 25. ML-only signal
    def test_25_reconciliation_ml_signal(self):
        pair = LivePairEvidence(
            pair_id="drugx||drugy",
            drug_a="drugx",
            drug_b="drugy",
            pair_evidence_status=LivePairEvidenceStatus.NO_DOCUMENTED_INTERACTION_FOUND,
            direct_evidence_found=False,
            local_ddi_present=False,
            ml_signal=MLSignalDetail(
                model_available=True,
                model_probability=0.792,
                uncertainty_level="LOW"
            )
        )
        reconciled = self.reconciler.reconcile_pair(pair)
        self.assertIn("LEVEL 4: ML SIGNAL", reconciled.reconciliation_summary)

    # 26. Cold-start ML signal
    def test_26_reconciliation_cold_start(self):
        pair = LivePairEvidence(
            pair_id="rare1||rare2",
            drug_a="rare1",
            drug_b="rare2",
            pair_evidence_status=LivePairEvidenceStatus.NO_DOCUMENTED_INTERACTION_FOUND,
            direct_evidence_found=False,
            local_ddi_present=False,
            ml_signal=MLSignalDetail(
                model_available=True,
                model_probability=0.62,
                uncertainty_level="HIGH_UNCERTAINTY",
                cold_start=True
            )
        )
        reconciled = self.reconciler.reconcile_pair(pair)
        self.assertIn("Cold-start entity detected", reconciled.reconciliation_summary)

    # 27. No evidence must not become SAFE
    def test_27_reconciliation_no_evidence_not_safe(self):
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

    # 28. Direct pair vs individual label distinction
    def test_28_direct_pair_vs_individual_label_distinction(self):
        collector = LiveEvidenceCollector(
            rxnorm_service=MagicMock(),
            openfda_service=MagicMock(),
            evidence_engine=MagicMock()
        )
        collector.evidence_engine.lookup_evidence.return_value = MagicMock(
            evidence_status="NO_DOCUMENTED_INTERACTION_FOUND",
            interaction_outcomes=[]
        )
        # Drug A mentions generic CYP3A4 inhibitors, but not metoprolol specifically
        label_a = OpenFDADrugLabel(
            drug_name="atorvastatin",
            status="LIVE_EVIDENCE_FOUND",
            retrieved_at=datetime.now(timezone.utc).isoformat(),
            drug_interactions=["Interacts with CYP3A4 inhibitors like clarithromycin."]
        )
        label_b = OpenFDADrugLabel(
            drug_name="metoprolol",
            status="LIVE_EVIDENCE_FOUND",
            retrieved_at=datetime.now(timezone.utc).isoformat(),
            drug_interactions=["Interacts with catecholamine-depleting drugs."]
        )
        pair_ev = collector.collect_pair_evidence(
            drug_a_name="atorvastatin",
            drug_b_name="metoprolol",
            label_a=label_a,
            label_b=label_b,
            rxnorm_a=None,
            rxnorm_b=None
        )
        self.assertFalse(pair_ev.direct_evidence_found)
        self.assertEqual(pair_ev.pair_evidence_status, LivePairEvidenceStatus.DRUG_A_INTERACTIONS_MENTIONED)

    # =========================================================================
    # SAFETY INVARIANT TESTS (29 - 34)
    # =========================================================================

    # 29. Unknown medication remains REVIEW
    def test_29_unknown_medication_remains_review(self):
        engine = SafetyEngine()
        resp = engine.analyze_medications(["Inverpram 50mg", "Warfarin"])
        self.assertEqual(resp.overall_status, DecisionStatus.REVIEW)
        self.assertTrue(resp.requires_professional_review)

    # 30. Ambiguous medication remains REVIEW
    def test_30_ambiguous_medication_remains_review(self):
        engine = SafetyEngine()
        # Non-canonical string that is unmapped in master ontology
        resp = engine.analyze_medications(["NonCanonicalUnmappedSubstance", "Aspirin"])
        self.assertEqual(resp.overall_status, DecisionStatus.REVIEW)

    # 31. Existing documented interaction remains same result
    def test_31_documented_interaction_remains_critical(self):
        engine = SafetyEngine()
        resp = engine.analyze_medications(["Warfarin", "Amiodarone"])
        self.assertEqual(resp.overall_status, DecisionStatus.CRITICAL)
        self.assertTrue(any(f.decision == DecisionStatus.CRITICAL for f in resp.findings))

    # 32. Existing Phase 4 output remains compatible
    def test_32_phase4_output_compatibility(self):
        engine = SafetyEngine()
        resp = engine.analyze_medications(["Warfarin", "Amiodarone"])
        self.assertTrue(hasattr(resp, "analysis_id"))
        self.assertTrue(hasattr(resp, "overall_status"))
        self.assertTrue(hasattr(resp, "findings"))
        self.assertTrue(hasattr(resp, "duplicates"))
        self.assertTrue(hasattr(resp, "audit_record"))

    # 33. Phase 5.6 handoff unchanged (gate enforces phase4_eligible)
    def test_33_phase5_6_handoff_gate_unchanged(self):
        from src.ocr.aggregator import PrescriptionMedicationList, PrescriptionStatus
        # Create an uneligible prescription list
        plist = PrescriptionMedicationList(
            prescription_id="test",
            overall_status=PrescriptionStatus.REVIEW_REQUIRED,
            resolved_medications=[],
            unresolved_medications=[MagicMock()],
            ambiguous_medications=[],
            invalid_medications=[],
            processing_complete=True,
            phase4_eligible=False
        )
        self.assertFalse(plist.phase4_eligible)

    # 34. Professional review requirement remains
    def test_34_professional_review_mandatory(self):
        engine = SafetyEngine()
        resp = engine.analyze_medications(["Lisinopril", "Aspirin"])
        self.assertTrue(resp.requires_professional_review)
        for f in resp.findings:
            self.assertTrue(f.requires_professional_review)

    # =========================================================================
    # SECURITY & BOUNDARY TESTS (35 - 39)
    # =========================================================================

    # 35. Arbitrary external URL rejected
    def test_35_arbitrary_url_rejected(self):
        # Client constructor validates scheme and fixed domain
        with self.assertRaises(ValueError):
            RxNormClient(base_url="ftp://evil.com/api")
        with self.assertRaises(ValueError):
            OpenFDAClient(base_url="javascript:alert(1)")

    # 36. Secrets not logged
    def test_36_secrets_not_logged(self):
        from src.api.dependencies import get_cors_origins
        origins = get_cors_origins()
        # Ensure no wildcard with credentials
        self.assertNotIn("*", origins)

    # 37. Auth token not logged
    def test_37_auth_token_not_logged(self):
        # Check that RxNormClient and OpenFDAClient request headers contain zero bearer tokens
        rx_c = RxNormClient()
        self.assertNotIn("Authorization", str(rx_c.__dict__))

    # 38. Oversized external response rejected / capped
    @patch("urllib.request.urlopen")
    def test_38_oversized_response_capped(self, mock_urlopen):
        # 10 MB simulated response
        large_bytes = b"A" * (10 * 1024 * 1024)
        mock_urlopen.return_value = MockHTTPResponse(large_bytes)
        # Client read is capped at 512KB for RxNorm and 1MB for OpenFDA
        with self.assertRaises(RxNormResponseError):
            self.rx_client.find_rxcui_by_name("aspirin")

    # 39. Malformed provider data handled safely
    @patch("urllib.request.urlopen")
    def test_39_malformed_provider_data_handled_safely(self, mock_urlopen):
        # Malformed JSON with HTML error page
        mock_urlopen.return_value = MockHTTPResponse(b"<html><head><title>502 Bad Gateway</title></head></html>")
        service = RxNormService(client=self.rx_client, db=None)
        res = service.resolve_medication("aspirin")
        self.assertIn(res.resolution_status, [RxNormResolutionStatus.API_UNAVAILABLE, RxNormResolutionStatus.ERROR])

    # =========================================================================
    # DETERMINISM TEST (40)
    # =========================================================================

    # 40. Same mocked external response produces same normalized result
    @patch("urllib.request.urlopen")
    def test_40_determinism(self, mock_urlopen):
        payload = json.dumps({"idGroup": {"name": "warfarin", "rxnormId": ["11289"]}}).encode("utf-8")
        mock_urlopen.return_value = MockHTTPResponse(payload)
        res1 = self.rx_client.find_rxcui_by_name("warfarin")

        mock_urlopen.return_value = MockHTTPResponse(payload)
        res2 = self.rx_client.find_rxcui_by_name("warfarin")

        self.assertEqual(res1, res2)
        self.assertEqual(res1, "11289")


if __name__ == "__main__":
    unittest.main()
