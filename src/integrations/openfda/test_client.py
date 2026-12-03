"""
MediSafe AI — openFDA Integration Unit Tests
Module: src/integrations/openfda/test_client.py

Tests 11-20:
11. Label found
12. Label not found (404 returns LIVE_EVIDENCE_NOT_FOUND)
13. Drug interaction section extraction
14. Warning section extraction
15. Contraindication section extraction
16. Malformed JSON response
17. HTTP 429 rate limit handling
18. Timeout error handling
19. PostgreSQL cache hit
20. Stale cache fallback on API failure
"""

import json
import unittest
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError, URLError
from datetime import datetime, timezone, timedelta

from src.integrations.openfda.client import OpenFDAClient
from src.integrations.openfda.schemas import OpenFDADrugLabel
from src.integrations.openfda.service import OpenFDAService
from src.integrations.openfda.exceptions import (
    OpenFDARateLimitError,
    OpenFDATimeoutError,
    OpenFDAResponseError
)


class MockHTTPResponse:
    def __init__(self, data: bytes, status: int = 200):
        self._data = data
        self.status = status

    def read(self, amt: int = -1):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass


class TestOpenFDAIntegration(unittest.TestCase):

    def setUp(self):
        self.client = OpenFDAClient(base_url="https://api.fda.gov/drug/label.json", timeout=1.0, max_retries=1)

    # 11. Label found
    @patch("urllib.request.urlopen")
    def test_11_label_found(self, mock_urlopen):
        mock_data = {
            "results": [{
                "openfda": {
                    "generic_name": ["WARFARIN SODIUM"],
                    "brand_name": ["COUMADIN"],
                    "spl_set_id": ["set-12345"]
                },
                "drug_interactions": ["Concomitant administration with amiodarone increases INR significantly."],
                "boxed_warning": ["Bleeding risk: can cause major or fatal bleeding."],
                "contraindications": ["Pregnancy except in women with mechanical heart valves."]
            }]
        }
        mock_urlopen.return_value = MockHTTPResponse(json.dumps(mock_data).encode("utf-8"))

        service = OpenFDAService(client=self.client, db=None)
        label = service.get_drug_label("warfarin")
        self.assertEqual(label.status, "LIVE_EVIDENCE_FOUND")
        self.assertEqual(label.generic_name, "WARFARIN SODIUM")
        self.assertIn("amiodarone", label.drug_interactions[0].lower())

    # 12. Label not found (404 cleanly produces LIVE_EVIDENCE_NOT_FOUND)
    @patch("urllib.request.urlopen")
    def test_12_label_not_found_produces_not_found(self, mock_urlopen):
        mock_urlopen.side_effect = HTTPError("url", 404, "Not Found", {}, None)

        service = OpenFDAService(client=self.client, db=None)
        label = service.get_drug_label("not_a_real_drug_xyz")
        self.assertEqual(label.status, "LIVE_EVIDENCE_NOT_FOUND")
        # Invariant: Never reports "SAFE"
        self.assertNotEqual(label.status, "SAFE")

    # 13. Interaction section extraction
    @patch("urllib.request.urlopen")
    def test_13_interaction_section_extraction(self, mock_urlopen):
        mock_data = {
            "results": [{
                "openfda": {"generic_name": ["LISINOPRIL"]},
                "drug_interactions": ["Potassium-sparing diuretics or potassium supplements may increase hyperkalemia risk."]
            }]
        }
        mock_urlopen.return_value = MockHTTPResponse(json.dumps(mock_data).encode("utf-8"))

        service = OpenFDAService(client=self.client, db=None)
        label = service.get_drug_label("lisinopril")
        self.assertEqual(len(label.drug_interactions), 1)
        self.assertIn("potassium", label.drug_interactions[0].lower())

    # 14. Warning section extraction
    @patch("urllib.request.urlopen")
    def test_14_warning_extraction(self, mock_urlopen):
        mock_data = {
            "results": [{
                "openfda": {"generic_name": ["ASPIRIN"]},
                "boxed_warning": ["Reye syndrome warning in children and teenagers."],
                "warnings": ["Gastrointestinal bleeding and ulceration warnings."]
            }]
        }
        mock_urlopen.return_value = MockHTTPResponse(json.dumps(mock_data).encode("utf-8"))

        service = OpenFDAService(client=self.client, db=None)
        label = service.get_drug_label("aspirin")
        self.assertGreaterEqual(len(label.boxed_warnings), 1)
        self.assertIn("reye", label.boxed_warnings[0].lower())

    # 15. Contraindication section extraction
    @patch("urllib.request.urlopen")
    def test_15_contraindication_extraction(self, mock_urlopen):
        mock_data = {
            "results": [{
                "openfda": {"generic_name": ["METFORMIN"]},
                "contraindications": ["Severe renal impairment (eGFR below 30 mL/min)."]
            }]
        }
        mock_urlopen.return_value = MockHTTPResponse(json.dumps(mock_data).encode("utf-8"))

        service = OpenFDAService(client=self.client, db=None)
        label = service.get_drug_label("metformin")
        self.assertGreaterEqual(len(label.contraindications), 1)
        self.assertIn("renal", label.contraindications[0].lower())

    # 16. Malformed JSON response
    @patch("urllib.request.urlopen")
    def test_16_malformed_json_response(self, mock_urlopen):
        mock_urlopen.return_value = MockHTTPResponse(b"MALFORMED_NON_JSON")
        # Client raises or Service catches and returns API_UNAVAILABLE
        service = OpenFDAService(client=self.client, db=None)
        label = service.get_drug_label("warfarin")
        self.assertEqual(label.status, "API_UNAVAILABLE")
        self.assertTrue(label.live_refresh_failed)

    # 17. HTTP 429 Rate Limit
    @patch("urllib.request.urlopen")
    def test_17_http_429_rate_limit(self, mock_urlopen):
        mock_urlopen.side_effect = HTTPError("url", 429, "Too Many Requests", {}, None)
        service = OpenFDAService(client=self.client, db=None)
        label = service.get_drug_label("warfarin")
        self.assertEqual(label.status, "RATE_LIMITED")
        self.assertTrue(label.live_refresh_failed)

    # 18. Timeout error handling
    @patch("urllib.request.urlopen")
    def test_18_timeout_handling(self, mock_urlopen):
        mock_urlopen.side_effect = URLError("timed out")
        service = OpenFDAService(client=self.client, db=None)
        label = service.get_drug_label("warfarin")
        self.assertEqual(label.status, "API_UNAVAILABLE")

    # 19. Cache hit
    def test_19_cache_hit(self):
        mock_cache = MagicMock()
        mock_label = OpenFDADrugLabel(
            drug_name="warfarin",
            generic_name="WARFARIN SODIUM",
            status="LIVE_EVIDENCE_FOUND",
            retrieved_at=datetime.now(timezone.utc).isoformat(),
            drug_interactions=["Interacts with NSAIDs and amiodarone."]
        )
        mock_cache.get.return_value = (mock_label, False)

        service = OpenFDAService(client=self.client, db=None)
        service.cache = mock_cache

        res = service.get_drug_label("warfarin")
        self.assertEqual(res.status, "LIVE_EVIDENCE_FOUND")
        self.assertFalse(res.stale)
        mock_cache.get.assert_called_once()

    # 20. Stale cache fallback on API failure
    @patch("urllib.request.urlopen")
    def test_20_stale_cache_fallback(self, mock_urlopen):
        mock_urlopen.side_effect = URLError("connection refused")
        mock_cache = MagicMock()
        stale_label = OpenFDADrugLabel(
            drug_name="warfarin",
            generic_name="WARFARIN SODIUM",
            status="LIVE_EVIDENCE_FOUND",
            retrieved_at=(datetime.now(timezone.utc) - timedelta(days=12)).isoformat(),
            drug_interactions=["Interacts with NSAIDs."],
            stale=True
        )
        mock_cache.get.return_value = (stale_label, True)

        service = OpenFDAService(client=self.client, db=None)
        service.cache = mock_cache

        res = service.get_drug_label("warfarin")
        self.assertEqual(res.status, "LIVE_EVIDENCE_FOUND")
        self.assertTrue(res.stale)
        self.assertTrue(res.live_refresh_failed)


if __name__ == "__main__":
    unittest.main()
