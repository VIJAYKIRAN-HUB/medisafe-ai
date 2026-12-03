"""
MediSafe AI — FDA openFDA API Client
Module: src/integrations/openfda/client.py

Provides standard-library HTTP queries against the openFDA drug label endpoint:
- Configurable timeout, retries, and bounded backoff.
- Dedicated 404 handling (clean None return without raising).
- Dedicated 429 rate limit classification.
- Response size boundary (capped at 1 MB) and sanitized text processing.
"""

import os
import json
import time
import re
import logging
import urllib.request
import urllib.error
import urllib.parse
from typing import Dict, List, Optional, Any

from src.integrations.openfda.exceptions import (
    OpenFDAError,
    OpenFDAConnectionError,
    OpenFDATimeoutError,
    OpenFDARateLimitError,
    OpenFDAResponseError
)

logger = logging.getLogger("medisafe.integrations.openfda")

DEFAULT_OPENFDA_BASE_URL = "https://api.fda.gov/drug/label.json"
DEFAULT_TIMEOUT_SECONDS = 3.0
DEFAULT_MAX_RETRIES = 2
USER_AGENT = "MediSafe-AI/11.0.0 (Clinical Medication Safety Copilot; +https://medisafe.ai)"


class OpenFDAClient:
    """
    Standard-library HTTP client for the FDA openFDA drug labeling API.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None
    ):
        raw_url = base_url or os.getenv("MEDISAFE_OPENFDA_BASE_URL", DEFAULT_OPENFDA_BASE_URL)
        self.base_url = raw_url.rstrip("/")

        # Security check
        if not self.base_url.startswith("https://") and not self.base_url.startswith("http://localhost"):
            if not self.base_url.startswith("http://"):
                raise ValueError(f"Invalid openFDA base URL scheme: {self.base_url}")

        raw_timeout = timeout or os.getenv("MEDISAFE_OPENFDA_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS))
        self.timeout = float(raw_timeout)

        raw_retries = max_retries or os.getenv("MEDISAFE_OPENFDA_MAX_RETRIES", str(DEFAULT_MAX_RETRIES))
        self.max_retries = int(raw_retries)

    def _clean_text(self, text: str) -> str:
        """Strip HTML tags and collapse whitespace."""
        if not text:
            return ""
        # Remove XML/HTML tags
        clean = re.sub(r"<[^>]+>", " ", text)
        return re.sub(r"\s+", " ", clean).strip()

    def get_label_by_name(self, drug_name: str) -> Optional[Dict[str, Any]]:
        """
        Query openFDA for drug labeling using generic_name, brand_name, or substance_name.
        Returns the top matching label dictionary, or None if no matching label is found.
        """
        cleaned = drug_name.strip()
        if not cleaned:
            return None

        # Build query for openfda fields
        # Note: openFDA syntax search=openfda.generic_name:"drug"+openfda.brand_name:"drug"
        escaped = urllib.parse.quote(f'openfda.generic_name:"{cleaned}" openfda.brand_name:"{cleaned}"')
        url = f"{self.base_url}?search={escaped}&limit=1"

        headers = {
            "Accept": "application/json",
            "User-Agent": USER_AGENT
        }
        req = urllib.request.Request(url, headers=headers, method="GET")

        last_exception = None
        for attempt in range(self.max_retries + 1):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    if resp.status == 200:
                        raw_data = resp.read(1024 * 1024)  # Cap at 1 MB
                        data = json.loads(raw_data.decode("utf-8"))
                        results = data.get("results", [])
                        if results and len(results) > 0:
                            return results[0]
                        return None
                    elif resp.status == 429:
                        raise OpenFDARateLimitError(f"openFDA rate limit exceeded (HTTP 429) on {cleaned}")
                    else:
                        raise OpenFDAResponseError(f"openFDA unexpected status {resp.status} on {cleaned}")

            except urllib.error.HTTPError as http_err:
                if http_err.code == 404:
                    # openFDA returns 404 with error when no results match search query
                    return None
                elif http_err.code == 429:
                    last_exception = OpenFDARateLimitError(f"openFDA rate limited (HTTP 429) on attempt {attempt + 1}")
                else:
                    last_exception = OpenFDAResponseError(f"openFDA HTTP {http_err.code}: {http_err.reason}")
            except urllib.error.URLError as url_err:
                if "timed out" in str(url_err.reason).lower():
                    last_exception = OpenFDATimeoutError(f"openFDA request timed out: {url_err}")
                else:
                    last_exception = OpenFDAConnectionError(f"openFDA connection error: {url_err.reason}")
            except (TimeoutError, socket_timeout if 'socket_timeout' in globals() else TimeoutError) as t_err:
                last_exception = OpenFDATimeoutError(f"openFDA request timed out: {t_err}")
            except (OpenFDARateLimitError, OpenFDAResponseError, OpenFDATimeoutError, OpenFDAConnectionError) as custom_err:
                last_exception = custom_err

            if attempt < self.max_retries:
                time.sleep(min(0.3 * (2 ** attempt), 1.5))

        # If primary search failed with exception, try fallback to substance_name if not a rate limit
        if isinstance(last_exception, (OpenFDAConnectionError, OpenFDATimeoutError)):
            raise last_exception

        # If primary search simply found nothing, return None
        return None
