"""
MediSafe AI — RxNorm Integration Unit Tests
Module: src/integrations/rxnorm/test_client.py

Tests 1-10:
1. Exact medication resolution
2. Successful RxCUI retrieval
3. Ambiguous response
4. Unresolved medication
5. HTTP 429 rate limit handling
6. Timeout error handling
7. Malformed JSON response
8. Bounded retry behavior
9. PostgreSQL cache hit
10. Stale cache fallback on API failure
"""

import json
import unittest
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError, URLError
from datetime import datetime, timezone, timedelta

from src.integrations.rxnorm.client import RxNormClient
from src.integrations.rxnorm.schemas import RxNormResolutionStatus, RxNormMedication
from src.integrations.rxnorm.service import RxNormService
from src.integrations.rxnorm.cache import RxNormCache
from src.integrations.rxnorm.exceptions import (
    RxNormRateLimitError,
    RxNormTimeoutError,
    RxNormResponseError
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


class TestRxNormIntegration(unittest.TestCase):

    def setUp(self):
        self.client = RxNormClient(base_url="https://rxnav.nlm.nih.gov/REST", timeout=1.0, max_retries=1)

    # 1. Exact medication resolution
    @patch("urllib.request.urlopen")
    def test_01_exact_medication_resolution(self, mock_urlopen):
        mock_urlopen.return_value = MockHTTPResponse(
            json.dumps({"idGroup": {"name": "warfarin", "rxnormId": ["11289"]}}).encode("utf-8")
        )
        rxcui = self.client.find_rxcui_by_name("warfarin")
        self.assertEqual(rxcui, "11289")

    # 2. Successful RxCUI retrieval
    @patch("urllib.request.urlopen")
    def test_02_successful_rxcui_properties(self, mock_urlopen):
        mock_urlopen.return_value = MockHTTPResponse(
            json.dumps({"properties": {"rxcui": "11289", "name": "Warfarin", "tty": "IN"}}).encode("utf-8")
        )
        props = self.client.get_rxcui_properties("11289")
        self.assertEqual(props.get("name"), "Warfarin")
        self.assertEqual(props.get("tty"), "IN")

    # 3. Ambiguous response
    @patch("urllib.request.urlopen")
    def test_03_ambiguous_response(self, mock_urlopen):
        # Exact lookup fails
        mock_exact = json.dumps({"idGroup": {"name": "metoprolol", "rxnormId": []}}).encode("utf-8")
        # Approximate lookup returns two close matches
        mock_approx = json.dumps({
            "approximateGroup": {
                "candidate": [
                    {"rxcui": "6918", "score": "85", "rank": "1"},
                    {"rxcui": "6919", "score": "82", "rank": "2"}
                ]
            }
        }).encode("utf-8")
        mock_props1 = json.dumps({"properties": {"rxcui": "6918", "name": "Metoprolol Tartrate", "tty": "PIN"}}).encode("utf-8")
        mock_props2 = json.dumps({"properties": {"rxcui": "6919", "name": "Metoprolol Succinate", "tty": "PIN"}}).encode("utf-8")

        mock_urlopen.side_effect = [
            MockHTTPResponse(mock_exact),
            MockHTTPResponse(mock_approx),
            MockHTTPResponse(mock_props1),
            MockHTTPResponse(mock_props2)
        ]

        service = RxNormService(client=self.client, db=None)
        res = service.resolve_medication("metoprolol")
        self.assertEqual(res.resolution_status, RxNormResolutionStatus.AMBIGUOUS)
        self.assertGreaterEqual(len(res.candidates), 2)

    # 4. Unresolved medication
    @patch("urllib.request.urlopen")
    def test_04_unresolved_medication(self, mock_urlopen):
        mock_exact = json.dumps({"idGroup": {"name": "xyznotadrug", "rxnormId": []}}).encode("utf-8")
        mock_approx = json.dumps({"approximateGroup": {"candidate": []}}).encode("utf-8")

        mock_urlopen.side_effect = [
            MockHTTPResponse(mock_exact),
            MockHTTPResponse(mock_approx)
        ]

        service = RxNormService(client=self.client, db=None)
        res = service.resolve_medication("xyznotadrug")
        self.assertEqual(res.resolution_status, RxNormResolutionStatus.UNRESOLVED)
        self.assertEqual(res.confidence, 0.0)

    # 5. HTTP 429 Rate Limit
    @patch("urllib.request.urlopen")
    def test_05_http_429_rate_limit(self, mock_urlopen):
        mock_urlopen.side_effect = HTTPError("url", 429, "Too Many Requests", {}, None)
        with self.assertRaises(RxNormRateLimitError):
            self.client.find_rxcui_by_name("aspirin")

    # 6. Timeout error handling
    @patch("urllib.request.urlopen")
    def test_06_timeout_error(self, mock_urlopen):
        mock_urlopen.side_effect = URLError("timed out")
        with self.assertRaises(RxNormTimeoutError):
            self.client.find_rxcui_by_name("aspirin")

    # 7. Malformed JSON response
    @patch("urllib.request.urlopen")
    def test_07_malformed_json_response(self, mock_urlopen):
        mock_urlopen.return_value = MockHTTPResponse(b"NOT_JSON_<<<>>>")
        with self.assertRaises(RxNormResponseError):
            self.client.find_rxcui_by_name("aspirin")

    # 8. Bounded retry behavior
    @patch("urllib.request.urlopen")
    def test_08_retry_behavior(self, mock_urlopen):
        # Attempt 1 fails, Attempt 2 succeeds
        mock_urlopen.side_effect = [
            URLError("temporary network glitch"),
            MockHTTPResponse(json.dumps({"idGroup": {"name": "aspirin", "rxnormId": ["1191"]}}).encode("utf-8"))
        ]
        rxcui = self.client.find_rxcui_by_name("aspirin")
        self.assertEqual(rxcui, "1191")
        self.assertEqual(mock_urlopen.call_count, 2)

    # 9. Cache hit
    def test_09_cache_hit(self):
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

        service = RxNormService(client=self.client, db=None)
        service.cache = mock_cache

        res = service.resolve_medication("warfarin")
        self.assertEqual(res.rxcui, "11289")
        self.assertFalse(res.stale)
        mock_cache.get.assert_called_once()

    # 10. Stale cache fallback on API failure
    @patch("urllib.request.urlopen")
    def test_10_stale_cache_fallback(self, mock_urlopen):
        mock_urlopen.side_effect = URLError("timed out")
        mock_cache = MagicMock()
        stale_med = RxNormMedication(
            input_name="warfarin",
            rxcui="11289",
            normalized_name="Warfarin",
            ingredient_names=["warfarin"],
            retrieved_at=(datetime.now(timezone.utc) - timedelta(days=10)).isoformat(),
            resolution_status=RxNormResolutionStatus.RESOLVED,
            confidence=1.0,
            stale=True
        )
        # Cache returns stale
        mock_cache.get.return_value = (stale_med, True)

        service = RxNormService(client=self.client, db=None)
        service.cache = mock_cache

        res = service.resolve_medication("warfarin")
        self.assertEqual(res.rxcui, "11289")
        self.assertTrue(res.stale)
        self.assertTrue(res.live_refresh_failed)


if __name__ == "__main__":
    unittest.main()
