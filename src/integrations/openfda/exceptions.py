"""
MediSafe AI — openFDA Integration Exceptions
Module: src/integrations/openfda/exceptions.py
"""


class OpenFDAError(Exception):
    """Base exception for openFDA API client and service operations."""
    pass


class OpenFDAConnectionError(OpenFDAError):
    """Raised when network connectivity to openFDA fails."""
    pass


class OpenFDATimeoutError(OpenFDAError):
    """Raised when an openFDA request times out."""
    pass


class OpenFDARateLimitError(OpenFDAError):
    """Raised when openFDA returns HTTP 429 Too Many Requests."""
    pass


class OpenFDAResponseError(OpenFDAError):
    """Raised when openFDA returns an unexpected or malformed response."""
    pass
