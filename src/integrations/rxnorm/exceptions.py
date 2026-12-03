"""
MediSafe AI — RxNorm Integration Exceptions
Module: src/integrations/rxnorm/exceptions.py
"""


class RxNormError(Exception):
    """Base exception for all RxNorm client and service operations."""
    pass


class RxNormConnectionError(RxNormError):
    """Raised when network connectivity to the NLM RxNorm API fails."""
    pass


class RxNormTimeoutError(RxNormError):
    """Raised when an RxNorm API request exceeds configured timeout boundary."""
    pass


class RxNormRateLimitError(RxNormError):
    """Raised when the NLM RxNorm service returns HTTP 429 Too Many Requests."""
    pass


class RxNormResponseError(RxNormError):
    """Raised when the RxNorm response payload is malformed or violates expectations."""
    pass
