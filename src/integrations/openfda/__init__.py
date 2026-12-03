"""
MediSafe AI — FDA openFDA Integration
Module: src/integrations/openfda/__init__.py
"""

from src.integrations.openfda.client import OpenFDAClient
from src.integrations.openfda.schemas import (
    EvidenceType,
    OpenFDALabelEvidence,
    OpenFDADrugLabel
)
from src.integrations.openfda.cache import OpenFDACache
from src.integrations.openfda.service import OpenFDAService
from src.integrations.openfda.exceptions import (
    OpenFDAError,
    OpenFDAConnectionError,
    OpenFDATimeoutError,
    OpenFDARateLimitError,
    OpenFDAResponseError
)

__all__ = [
    "OpenFDAClient",
    "EvidenceType",
    "OpenFDALabelEvidence",
    "OpenFDADrugLabel",
    "OpenFDACache",
    "OpenFDAService",
    "OpenFDAError",
    "OpenFDAConnectionError",
    "OpenFDATimeoutError",
    "OpenFDARateLimitError",
    "OpenFDAResponseError"
]
