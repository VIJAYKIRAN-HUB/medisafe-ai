"""
MediSafe AI — Gemini Integration Exceptions
Module: src/integrations/gemini/exceptions.py

Explicit, structured exception hierarchy for Google Gemini API integration.
Ensures network, authentication, rate limits, and schema errors are accurately
classified and handled without leaking secrets or crashing clinical pipelines.
"""

from typing import Optional


class GeminiError(Exception):
    """Base exception for all Gemini integration errors."""
    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        raw_error: Optional[str] = None,
        latency_ms: float = 0.0
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.raw_error = raw_error
        self.latency_ms = latency_ms


class GeminiAuthError(GeminiError):
    """Raised when API key is missing, invalid, or unauthorized (HTTP 401/403)."""
    pass


class GeminiRateLimitError(GeminiError):
    """Raised when the Gemini API returns HTTP 429 Too Many Requests."""
    pass


class GeminiQuotaError(GeminiError):
    """Raised when Gemini project quota or daily token limit is exhausted."""
    pass


class GeminiTimeoutError(GeminiError):
    """Raised when an outbound HTTP request to Gemini exceeds the configured timeout."""
    pass


class GeminiResponseError(GeminiError):
    """Raised when Gemini returns a 5xx error, malformed JSON, or non-conforming schema."""
    pass


class GeminiConfigurationError(GeminiError):
    """Raised when required Gemini configuration is invalid or disabled."""
    pass
