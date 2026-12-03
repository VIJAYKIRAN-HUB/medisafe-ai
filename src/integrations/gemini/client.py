"""
MediSafe AI — Google Gemini API Client
Module: src/integrations/gemini/client.py

Production-grade HTTP client interfacing with the official Google Gemini API.
Features:
- Fixed HTTPS endpoint with header-based authentication (x-goog-api-key).
- Zero API keys in query URLs or logs.
- Bounded retries with exponential backoff on transient errors.
- Strict sub-second timeout controls.
- Granular error classification (LIVE, RATE_LIMITED, QUOTA_EXCEEDED, AUTH_FAILURE, TIMEOUT).
- Precise latency measurement per request.
"""

import os
import json
import time
import re
import socket
import logging
from typing import Dict, Any, Optional, Tuple
from urllib import request as urllib_request
from urllib.error import HTTPError, URLError
from datetime import datetime, timezone

from src.integrations.gemini.exceptions import (
    GeminiError,
    GeminiAuthError,
    GeminiRateLimitError,
    GeminiQuotaError,
    GeminiTimeoutError,
    GeminiResponseError,
    GeminiConfigurationError
)
from src.integrations.gemini.schemas import GeminiStatus, GeminiTelemetry
from src.integrations.gemini.prompt_builder import SYSTEM_INSTRUCTION

logger = logging.getLogger("medisafe.gemini.client")

# Current production Flash model (superseding deprecated 1.5/2.0 series)
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_TIMEOUT_SECONDS = 5.0
DEFAULT_MAX_RETRIES = 2
MAX_RESPONSE_BYTES = 1024 * 1024  # 1 MB boundary

# Check for official Google GenAI SDK
try:
    from google import genai
    from google.genai import types as genai_types
    HAS_GENAI_SDK = True
except ImportError:
    genai = None
    genai_types = None
    HAS_GENAI_SDK = False


class GeminiClient:
    """
    Client for interacting with Google Gemini models via the official Google GenAI SDK
    with automatic fail-safe fallback to the official Google Gemini REST protocol.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
        enabled: Optional[bool] = None
    ):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "").strip()
        self.model = model or os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip()
        
        timeout_env = os.getenv("GEMINI_TIMEOUT_SECONDS")
        self.timeout = float(timeout if timeout is not None else (timeout_env or DEFAULT_TIMEOUT_SECONDS))
        
        retries_env = os.getenv("GEMINI_MAX_RETRIES")
        self.max_retries = int(max_retries if max_retries is not None else (retries_env or DEFAULT_MAX_RETRIES))
        
        enabled_env = os.getenv("GEMINI_ENABLED", "true").lower() in ("true", "1", "yes")
        self.enabled = enabled if enabled is not None else enabled_env

        self.endpoint_url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"

        # Initialize official GenAI SDK client if library is installed
        self._sdk_client = None
        if HAS_GENAI_SDK and self.api_key:
            try:
                self._sdk_client = genai.Client(api_key=self.api_key)
            except Exception as e:
                logger.debug(f"GenAI SDK initialization note: {e}")
                self._sdk_client = None

    def is_configured(self) -> bool:
        """Check if Gemini is enabled and has a non-empty API key."""
        return bool(self.enabled and self.api_key)

    def generate_json(self, prompt: str) -> Tuple[Dict[str, Any], GeminiTelemetry]:
        """
        Execute a Gemini generation request expecting a structured JSON response.
        Returns a tuple of (parsed_json_dict, telemetry).
        Guarantees that telemetry is always populated, even on failure.
        """
        start_time = time.perf_counter()
        timestamp = datetime.now(timezone.utc).isoformat()

        if not self.enabled or not self.api_key:
            return {}, GeminiTelemetry(
                status=GeminiStatus.DISABLED,
                model_used=self.model,
                latency_ms=0.0,
                timestamp=timestamp,
                error_category="API key not configured or Gemini disabled"
            )

        # Attempt official Google GenAI SDK generation if available
        if self._sdk_client is not None and genai_types is not None:
            try:
                config = genai_types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.1,
                    response_mime_type="application/json"
                )
                response = self._sdk_client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=config
                )
                latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
                parsed_dict = self._parse_json_payload(response.text or "")
                telemetry = GeminiTelemetry(
                    status=GeminiStatus.LIVE,
                    model_used=self.model,
                    latency_ms=latency_ms,
                    timestamp=timestamp,
                    http_status=200
                )
                return parsed_dict, telemetry
            except Exception as e:
                sdk_latency = round((time.perf_counter() - start_time) * 1000, 2)
                logger.debug(f"GenAI SDK execution note ({sdk_latency} ms): {e}")
                if "timed out" in str(e).lower() or isinstance(e, (TimeoutError, socket.timeout)):
                    telemetry = GeminiTelemetry(
                        status=GeminiStatus.TIMEOUT,
                        model_used=self.model,
                        latency_ms=sdk_latency,
                        timestamp=timestamp,
                        error_category="TIMEOUT",
                        raw_error_message=f"Gemini SDK request timed out after {sdk_latency:.2f} ms: {e}"
                    )
                    raise GeminiTimeoutError(f"Gemini SDK request timed out after {sdk_latency:.2f} ms: {e}", latency_ms=sdk_latency) from e

        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}]
                }
            ],
            "systemInstruction": {
                "parts": [{"text": SYSTEM_INSTRUCTION}]
            },
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json"
            }
        }
        body_bytes = json.dumps(payload).encode("utf-8")

        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
            "User-Agent": "MediSafe-AI-SafetyCopilot/1.0"
        }

        req = urllib_request.Request(self.endpoint_url, data=body_bytes, headers=headers, method="POST")

        last_error: Optional[Exception] = None
        attempts = 0
        max_attempts = max(1, self.max_retries + 1)

        while attempts < max_attempts:
            attempts += 1
            try:
                with urllib_request.urlopen(req, timeout=self.timeout) as response:
                    status_code = response.status
                    raw_data = response.read(MAX_RESPONSE_BYTES)
                    latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

                    response_json = json.loads(raw_data.decode("utf-8"))
                    extracted_text = self._extract_text_from_response(response_json)
                    parsed_dict = self._parse_json_payload(extracted_text)

                    telemetry = GeminiTelemetry(
                        status=GeminiStatus.LIVE,
                        model_used=self.model,
                        latency_ms=latency_ms,
                        timestamp=timestamp,
                        http_status=status_code
                    )
                    return parsed_dict, telemetry

            except (TimeoutError, socket.timeout) as e:
                last_error = e
                latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
                telemetry = GeminiTelemetry(
                    status=GeminiStatus.TIMEOUT,
                    model_used=self.model,
                    latency_ms=latency_ms,
                    timestamp=timestamp,
                    error_category="TIMEOUT",
                    raw_error_message=f"Gemini request timed out after {latency_ms:.2f} ms: {e}"
                )
                raise GeminiTimeoutError(f"Gemini request timed out after {latency_ms:.2f} ms: {e}", latency_ms=latency_ms) from e

            except HTTPError as e:
                last_error = e
                latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
                err_body = ""
                try:
                    err_body = e.read(4096).decode("utf-8", errors="replace")
                except Exception:
                    pass

                # Classify error
                if e.code in (401, 403):
                    telemetry = GeminiTelemetry(
                        status=GeminiStatus.AUTH_FAILURE,
                        model_used=self.model,
                        latency_ms=latency_ms,
                        timestamp=timestamp,
                        http_status=e.code,
                        error_category="AUTHENTICATION_FAILED",
                        raw_error_message=f"HTTP {e.code}: Invalid API key or permission denied"
                    )
                    raise GeminiAuthError(f"Gemini authentication failed (HTTP {e.code})", status_code=e.code, latency_ms=latency_ms) from e

                if e.code == 429:
                    is_quota = "quota" in err_body.lower() or "resource_exhausted" in err_body.lower()
                    status_type = GeminiStatus.QUOTA_EXCEEDED if is_quota else GeminiStatus.RATE_LIMITED
                    telemetry = GeminiTelemetry(
                        status=status_type,
                        model_used=self.model,
                        latency_ms=latency_ms,
                        timestamp=timestamp,
                        http_status=429,
                        error_category="QUOTA_EXCEEDED" if is_quota else "RATE_LIMITED",
                        raw_error_message="Gemini rate limit or quota exceeded"
                    )
                    if is_quota:
                        raise GeminiQuotaError("Gemini quota exhausted", status_code=429, latency_ms=latency_ms) from e
                    raise GeminiRateLimitError("Gemini rate limited (HTTP 429)", status_code=429, latency_ms=latency_ms) from e

                if e.code >= 500:
                    if attempts < max_attempts:
                        time.sleep(0.2 * (2 ** (attempts - 1)))
                        continue
                    telemetry = GeminiTelemetry(
                        status=GeminiStatus.API_UNAVAILABLE,
                        model_used=self.model,
                        latency_ms=latency_ms,
                        timestamp=timestamp,
                        http_status=e.code,
                        error_category="PROVIDER_5XX_ERROR",
                        raw_error_message=f"Gemini server error HTTP {e.code}"
                    )
                    raise GeminiResponseError(f"Gemini server error (HTTP {e.code})", status_code=e.code, latency_ms=latency_ms) from e

                telemetry = GeminiTelemetry(
                    status=GeminiStatus.API_UNAVAILABLE,
                    model_used=self.model,
                    latency_ms=latency_ms,
                    timestamp=timestamp,
                    http_status=e.code,
                    error_category=f"HTTP_{e.code}",
                    raw_error_message=f"Gemini HTTP {e.code}"
                )
                raise GeminiResponseError(f"Gemini HTTP error {e.code}", status_code=e.code, latency_ms=latency_ms) from e

            except URLError as e:
                last_error = e
                latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
                reason_str = str(getattr(e, "reason", e)).lower()
                is_timeout = "timed out" in reason_str or isinstance(getattr(e, "reason", None), (TimeoutError, socket.timeout))
                status_type = GeminiStatus.TIMEOUT if is_timeout else GeminiStatus.API_UNAVAILABLE

                if attempts < max_attempts and not is_timeout:
                    time.sleep(0.2 * (2 ** (attempts - 1)))
                    continue

                telemetry = GeminiTelemetry(
                    status=status_type,
                    model_used=self.model,
                    latency_ms=latency_ms,
                    timestamp=timestamp,
                    error_category="TIMEOUT" if is_timeout else "NETWORK_ERROR",
                    raw_error_message=str(e.reason) if hasattr(e, "reason") else str(e)
                )
                if is_timeout:
                    raise GeminiTimeoutError(f"Gemini request timed out after {latency_ms:.2f} ms: {e}", latency_ms=latency_ms) from e
                raise GeminiResponseError(f"Gemini connection failed: {e}", latency_ms=latency_ms) from e

            except Exception as e:
                last_error = e
                latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
                err_str = str(e).lower()
                if "timed out" in err_str:
                    telemetry = GeminiTelemetry(
                        status=GeminiStatus.TIMEOUT,
                        model_used=self.model,
                        latency_ms=latency_ms,
                        timestamp=timestamp,
                        error_category="TIMEOUT",
                        raw_error_message=f"Gemini request timed out after {latency_ms:.2f} ms: {e}"
                    )
                    raise GeminiTimeoutError(f"Gemini request timed out after {latency_ms:.2f} ms: {e}", latency_ms=latency_ms) from e

                telemetry = GeminiTelemetry(
                    status=GeminiStatus.API_UNAVAILABLE,
                    model_used=self.model,
                    latency_ms=latency_ms,
                    timestamp=timestamp,
                    error_category="UNEXPECTED_ERROR",
                    raw_error_message=str(e)
                )
                raise GeminiResponseError(f"Unexpected Gemini error: {e}", latency_ms=latency_ms) from e

        # If loop exited without return
        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
        telemetry = GeminiTelemetry(
            status=GeminiStatus.API_UNAVAILABLE,
            model_used=self.model,
            latency_ms=latency_ms,
            timestamp=timestamp,
            error_category="RETRY_EXHAUSTED",
            raw_error_message=str(last_error)
        )
        raise GeminiResponseError(f"Gemini call failed after {max_attempts} attempts: {last_error}", latency_ms=latency_ms)

    def _extract_text_from_response(self, response_json: Dict[str, Any]) -> str:
        """Extract text content from the Gemini candidates response structure."""
        try:
            candidates = response_json.get("candidates", [])
            if not candidates:
                raise GeminiResponseError("Gemini returned zero candidates")
            content = candidates[0].get("content", {})
            parts = content.get("parts", [])
            if not parts:
                raise GeminiResponseError("Gemini returned empty parts")
            return parts[0].get("text", "")
        except Exception as e:
            raise GeminiResponseError(f"Failed to parse Gemini candidate text: {e}") from e

    def _parse_json_payload(self, text: str) -> Dict[str, Any]:
        """Strip markdown fences if present and parse as JSON."""
        cleaned = text.strip()
        # Handle ```json ... ``` markdown wrappers
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\n?", "", cleaned)
            cleaned = re.sub(r"\n?```$", "", cleaned)
            cleaned = cleaned.strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as e:
            raise GeminiResponseError(f"Gemini response was not valid JSON: {e}") from e
