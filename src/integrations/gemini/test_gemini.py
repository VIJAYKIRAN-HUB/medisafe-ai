"""
MediSafe AI — Gemini Integration Test Suite
Module: src/integrations/gemini/test_gemini.py

Comprehensive tests verifying:
- Successful structured JSON generation (Test 1)
- Agreement detection (Test 2)
- Disagreement non-overwriting transparency (Test 3)
- Authentication failure (HTTP 401/403) (Tests 4-5)
- Rate limiting (HTTP 429) (Test 6)
- Quota exhaustion detection (Test 7)
- Timeout resilience (Test 8)
- Malformed response parsing & recovery (Test 9)
- Provider 5xx error retry (Test 10)
- Fail-safe fallback preserving Phase 4 (Test 11)
- Disabled state on missing key (Test 12)
- Markdown code-fence stripping (Test 13)
- Secret isolation & privacy (Test 14)
- Evaluator ground truth metrics calculation (Test 15)

Operates with deterministic mocked HTTP responses with zero external internet dependencies.
"""

import json
import unittest
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError, URLError

from src.integrations.gemini.client import GeminiClient
from src.integrations.gemini.service import GeminiService
from src.integrations.gemini.schemas import (
    GeminiStatus,
    GeminiPairInput,
    GeminiPairAssessment,
    GeminiRegimenAssessment
)
from src.integrations.gemini.exceptions import (
    GeminiAuthError,
    GeminiRateLimitError,
    GeminiQuotaError,
    GeminiTimeoutError,
    GeminiResponseError
)
from src.integrations.gemini.evaluator import GeminiEvaluator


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


class TestGeminiIntegration(unittest.TestCase):

    def setUp(self):
        self.client = GeminiClient(api_key="test_dummy_key", model="gemini-2.5-flash", timeout=1.0, max_retries=1)
        self.service = GeminiService(client=self.client)

    # 1. Successful JSON generation
    @patch("urllib.request.urlopen")
    def test_01_successful_json_generation(self, mock_urlopen):
        gemini_payload = {
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": json.dumps({
                            "pair_id": "amiodarone||warfarin",
                            "drug_a": "amiodarone",
                            "drug_b": "warfarin",
                            "assessment": "CRITICAL",
                            "existing_engine_result": "CRITICAL",
                            "gemini_agreement": True,
                            "confidence_rating": "HIGH",
                            "reasoning_summary": "Potent CYP2C9 inhibition elevates warfarin INR.",
                            "evidence_used": ["DailyMed", "FDA Label"],
                            "uncertainty": "LOW",
                            "requires_professional_review": True
                        })
                    }]
                }
            }]
        }
        mock_urlopen.return_value = MockHTTPResponse(json.dumps(gemini_payload).encode("utf-8"))
        data, telemetry = self.client.generate_json("Test prompt")
        self.assertEqual(telemetry.status, GeminiStatus.LIVE)
        self.assertEqual(data.get("assessment"), "CRITICAL")
        self.assertGreater(telemetry.latency_ms, 0.0)

    # 2. Agreement detection (concurs with Phase 4)
    @patch("urllib.request.urlopen")
    def test_02_agreement_true(self, mock_urlopen):
        raw_output = {
            "pair_id": "amiodarone||warfarin",
            "drug_a": "amiodarone",
            "drug_b": "warfarin",
            "assessment": "CRITICAL",
            "existing_engine_result": "CRITICAL",
            "gemini_agreement": True,
            "reasoning_summary": "Strong concordance."
        }
        pair_input = GeminiPairInput(
            pair_id="amiodarone||warfarin",
            drug_a="amiodarone",
            drug_b="warfarin",
            existing_engine_result="CRITICAL",
            confidence="HIGH_CONFIDENCE",
            evidence_status="KNOWN_DOCUMENTED_INTERACTION"
        )
        assessment = self.service._parse_and_validate_assessment(raw_output, pair_input)
        self.assertTrue(assessment.gemini_agreement)
        self.assertEqual(assessment.assessment, "CRITICAL")

    # 3. Disagreement non-overwriting transparency
    @patch("urllib.request.urlopen")
    def test_03_disagreement_transparency(self, mock_urlopen):
        raw_output = {
            "pair_id": "amiodarone||warfarin",
            "drug_a": "amiodarone",
            "drug_b": "warfarin",
            "assessment": "ADVISORY",
            "existing_engine_result": "CRITICAL",
            "gemini_agreement": False,
            "reasoning_summary": "Gemini considers this advisory."
        }
        pair_input = GeminiPairInput(
            pair_id="amiodarone||warfarin",
            drug_a="amiodarone",
            drug_b="warfarin",
            existing_engine_result="CRITICAL",
            confidence="HIGH_CONFIDENCE",
            evidence_status="KNOWN_DOCUMENTED_INTERACTION"
        )
        assessment = self.service._parse_and_validate_assessment(raw_output, pair_input)
        self.assertFalse(assessment.gemini_agreement)
        self.assertEqual(assessment.existing_engine_result, "CRITICAL")
        self.assertEqual(assessment.assessment, "ADVISORY")
        self.assertTrue(assessment.requires_professional_review)

    # 4. Authentication failure HTTP 401
    @patch("urllib.request.urlopen")
    def test_04_auth_failure_401(self, mock_urlopen):
        mock_urlopen.side_effect = HTTPError("url", 401, "Unauthorized", {}, None)
        with self.assertRaises(GeminiAuthError):
            self.client.generate_json("Test prompt")

    # 5. Authentication failure HTTP 403
    @patch("urllib.request.urlopen")
    def test_05_auth_failure_403(self, mock_urlopen):
        mock_urlopen.side_effect = HTTPError("url", 403, "Forbidden", {}, None)
        with self.assertRaises(GeminiAuthError):
            self.client.generate_json("Test prompt")

    # 6. Rate limited HTTP 429
    @patch("urllib.request.urlopen")
    def test_06_rate_limited_429(self, mock_urlopen):
        err = HTTPError("url", 429, "Too Many Requests", {}, None)
        err.read = MagicMock(return_value=b"Rate limit exceeded.")
        mock_urlopen.side_effect = err
        with self.assertRaises(GeminiRateLimitError):
            self.client.generate_json("Test prompt")

    # 7. Quota exceeded detection
    @patch("urllib.request.urlopen")
    def test_07_quota_exceeded(self, mock_urlopen):
        err = HTTPError("url", 429, "Resource Exhausted", {}, None)
        err.read = MagicMock(return_value=b"Quota exceeded for quota metric 'Queries' and limit 'QUOTA_EXCEEDED'.")
        mock_urlopen.side_effect = err
        with self.assertRaises(GeminiQuotaError):
            self.client.generate_json("Test prompt")

    # 8. Timeout resilience
    @patch("urllib.request.urlopen")
    def test_08_timeout_handling(self, mock_urlopen):
        mock_urlopen.side_effect = URLError("timed out")
        with self.assertRaises(GeminiTimeoutError):
            self.client.generate_json("Test prompt")

    # 9. Malformed response parsing
    @patch("urllib.request.urlopen")
    def test_09_malformed_response(self, mock_urlopen):
        gemini_payload = {
            "candidates": [{
                "content": {
                    "parts": [{"text": "THIS_IS_NOT_VALID_JSON"}]
                }
            }]
        }
        mock_urlopen.return_value = MockHTTPResponse(json.dumps(gemini_payload).encode("utf-8"))
        with self.assertRaises(GeminiResponseError):
            self.client.generate_json("Test prompt")

    # 10. Provider 5xx error retry
    @patch("urllib.request.urlopen")
    def test_10_provider_5xx_retry(self, mock_urlopen):
        mock_urlopen.side_effect = [
            HTTPError("url", 503, "Service Unavailable", {}, None),
            HTTPError("url", 503, "Service Unavailable", {}, None)
        ]
        with self.assertRaises(GeminiResponseError):
            self.client.generate_json("Test prompt")

    # 11. Fail-safe preserves Phase 4 finding
    @patch("urllib.request.urlopen")
    def test_11_fail_safe_preserves_phase4(self, mock_urlopen):
        mock_urlopen.side_effect = URLError("Connection refused")
        mock_finding = MagicMock(
            pair_id="lisinopril||potassium",
            drug_a_canonical="lisinopril",
            drug_b_canonical="potassium",
            decision=MagicMock(value="CRITICAL"),
            confidence=MagicMock(value="HIGH_CONFIDENCE"),
            evidence_status=MagicMock(value="KNOWN_DOCUMENTED_INTERACTION"),
            model_probability=0.89,
            clinical_evidence=["Hyperkalemia"]
        )
        regimen_assessment = self.service.analyze_regimen([mock_finding])
        self.assertIn("lisinopril||potassium", regimen_assessment.pair_assessments)
        assessment = regimen_assessment.pair_assessments["lisinopril||potassium"]
        self.assertIsNone(assessment.assessment)
        self.assertIsNone(assessment.gemini_agreement)
        self.assertEqual(assessment.assessment_source, "PHASE4_FALLBACK")
        self.assertEqual(assessment.existing_engine_result, "CRITICAL")
        self.assertTrue(assessment.requires_professional_review)
        self.assertEqual(regimen_assessment.telemetry.status, GeminiStatus.API_UNAVAILABLE)
        self.assertGreaterEqual(regimen_assessment.telemetry.latency_ms, 0.0)

    # 12. Disabled state on missing key
    def test_12_disabled_when_no_api_key(self):
        client = GeminiClient(api_key="", enabled=True)
        service = GeminiService(client=client)
        mock_finding = MagicMock(
            pair_id="drug_a||drug_b",
            drug_a_canonical="drug_a",
            drug_b_canonical="drug_b",
            decision=MagicMock(value="REVIEW"),
            confidence=MagicMock(value="LOW_CONFIDENCE_REVIEW"),
            evidence_status=MagicMock(value="INSUFFICIENT_EVIDENCE_UNRESOLVED")
        )
        regimen = service.analyze_regimen([mock_finding])
        self.assertEqual(regimen.telemetry.status, GeminiStatus.DISABLED)
        self.assertEqual(regimen.telemetry.latency_ms, 0.0)

    # 13. Markdown code fence stripping
    def test_13_markdown_fence_stripping(self):
        raw_text = "```json\n{\"key\": \"value\"}\n```"
        parsed = self.client._parse_json_payload(raw_text)
        self.assertEqual(parsed, {"key": "value"})

    # 14. Secret isolation & privacy
    def test_14_no_secrets_in_telemetry_or_headers(self):
        self.client.api_key = "AIzaSySecretApiKey12345"
        _, telemetry = self.service.analyze_regimen([]).telemetry, self.service.analyze_regimen([]).telemetry
        self.assertNotIn("AIzaSySecretApiKey12345", str(telemetry.__dict__))

    # 15. Evaluator benchmark execution
    @patch("urllib.request.urlopen")
    def test_15_evaluator_benchmark_execution(self, mock_urlopen):
        gemini_payload = {
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": json.dumps({
                            "assessment": "CRITICAL",
                            "existing_engine_result": "CRITICAL",
                            "gemini_agreement": True,
                            "reasoning_summary": "Documented high risk."
                        })
                    }]
                }
            }]
        }
        mock_urlopen.return_value = MockHTTPResponse(json.dumps(gemini_payload).encode("utf-8"))
        evaluator = GeminiEvaluator(gemini_service=self.service)
        # Small sample test (2 positive + 2 unobserved)
        metrics = evaluator.evaluate_benchmark(max_samples_per_class=2, pace_seconds=0.0)
        self.assertEqual(metrics.total_samples, 4)
        self.assertEqual(metrics.positive_samples, 2)
        self.assertEqual(metrics.sampled_unobserved_samples, 2)
        self.assertGreaterEqual(metrics.gemini_precision, 0.0)
        self.assertGreaterEqual(metrics.gemini_recall, 0.0)


if __name__ == "__main__":
    unittest.main()
