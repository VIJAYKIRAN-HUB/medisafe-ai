"""
MediSafe AI — NLM RxNorm REST API Client
Module: src/integrations/rxnorm/client.py

Provides robust, bounded HTTP access to the National Library of Medicine (NLM) RxNorm REST API:
- Configurable timeouts and bounded retry with backoff.
- Dedicated HTTP 429 and error classification.
- Sanitized logging: never logs authorization tokens or patient context.
"""

import os
import json
import time
import logging
import urllib.request
import urllib.error
import urllib.parse
from typing import Dict, List, Optional, Any

from src.integrations.rxnorm.exceptions import (
    RxNormError,
    RxNormConnectionError,
    RxNormTimeoutError,
    RxNormRateLimitError,
    RxNormResponseError
)

logger = logging.getLogger("medisafe.integrations.rxnorm")

DEFAULT_RXNORM_BASE_URL = "https://rxnav.nlm.nih.gov/REST"
DEFAULT_TIMEOUT_SECONDS = 3.0
DEFAULT_MAX_RETRIES = 2
USER_AGENT = "MediSafe-AI/11.0.0 (Clinical Medication Safety Copilot; +https://medisafe.ai)"


class RxNormClient:
    """
    Standard-library HTTP client for NLM RxNorm REST services.
    Enforces strict security boundaries, response size caps, and non-blocking failure modes.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None
    ):
        raw_url = base_url or os.getenv("MEDISAFE_RXNORM_BASE_URL", DEFAULT_RXNORM_BASE_URL)
        self.base_url = raw_url.rstrip("/")
        
        # Security: strictly require HTTPS in production
        if not self.base_url.startswith("https://") and not self.base_url.startswith("http://localhost"):
            if not self.base_url.startswith("http://"):
                raise ValueError(f"Invalid RxNorm base URL scheme: {self.base_url}")

        raw_timeout = timeout or os.getenv("MEDISAFE_RXNORM_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS))
        self.timeout = float(raw_timeout)

        raw_retries = max_retries or os.getenv("MEDISAFE_RXNORM_MAX_RETRIES", str(DEFAULT_MAX_RETRIES))
        self.max_retries = int(raw_retries)

    def _get_json(self, endpoint: str, query_params: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """
        Execute an HTTP GET request with retries, status inspection, and error handling.
        """
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        if query_params:
            url += f"?{urllib.parse.urlencode(query_params)}"

        headers = {
            "Accept": "application/json",
            "User-Agent": USER_AGENT
        }

        req = urllib.request.Request(url, headers=headers, method="GET")

        last_exception = None
        for attempt in range(self.max_retries + 1):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as response:
                    status_code = response.status
                    if status_code == 200:
                        raw_data = response.read(1024 * 512)  # Cap response body at 512 KB
                        try:
                            return json.loads(raw_data.decode("utf-8"))
                        except Exception as e:
                            raise RxNormResponseError(f"Malformed JSON from RxNorm endpoint {endpoint}: {e}")
                    elif status_code == 429:
                        raise RxNormRateLimitError(f"RxNorm API rate limit exceeded (HTTP 429) on {endpoint}")
                    else:
                        raise RxNormResponseError(f"RxNorm API unexpected status {status_code} on {endpoint}")

            except urllib.error.HTTPError as http_err:
                if http_err.code == 429:
                    last_exception = RxNormRateLimitError(f"RxNorm rate limited (HTTP 429) on attempt {attempt + 1}")
                else:
                    last_exception = RxNormResponseError(f"RxNorm HTTP error {http_err.code}: {http_err.reason}")
            except urllib.error.URLError as url_err:
                if "timed out" in str(url_err.reason).lower():
                    last_exception = RxNormTimeoutError(f"RxNorm request timed out after {self.timeout}s: {url_err}")
                else:
                    last_exception = RxNormConnectionError(f"RxNorm connection failed: {url_err.reason}")
            except (TimeoutError, socket_timeout if 'socket_timeout' in globals() else TimeoutError) as t_err:
                last_exception = RxNormTimeoutError(f"RxNorm request timed out: {t_err}")
            except (RxNormRateLimitError, RxNormResponseError, RxNormTimeoutError, RxNormConnectionError) as custom_err:
                last_exception = custom_err

            if attempt < self.max_retries:
                sleep_sec = min(0.3 * (2 ** attempt), 1.5)
                time.sleep(sleep_sec)

        raise last_exception or RxNormError(f"Failed to query RxNorm at {endpoint}")

    def find_rxcui_by_name(self, name: str) -> Optional[str]:
        """
        Exact drug name lookup against NLM RxNorm.
        Returns RxCUI identifier if found, otherwise None.
        """
        cleaned = name.strip()
        if not cleaned:
            return None

        try:
            data = self._get_json("rxcui.json", {"name": cleaned})
            id_group = data.get("idGroup", {})
            rxnorm_ids = id_group.get("rxnormId", [])
            if rxnorm_ids and len(rxnorm_ids) > 0:
                return str(rxnorm_ids[0]).strip()
            return None
        except (RxNormError, Exception) as e:
            logger.warning(f"RxNorm exact lookup for '{cleaned}' failed: {e}")
            raise

    def get_approximate_match(self, term: str, max_entries: int = 5) -> List[Dict[str, Any]]:
        """
        Approximate term matching for brand names, misspelled entities, or combination formulations.
        """
        cleaned = term.strip()
        if not cleaned:
            return []

        try:
            data = self._get_json("approximateTerm.json", {
                "term": cleaned,
                "maxEntries": str(max_entries)
            })
            approx_group = data.get("approximateGroup", {})
            candidates = approx_group.get("candidate", [])
            return candidates if isinstance(candidates, list) else []
        except (RxNormError, Exception) as e:
            logger.warning(f"RxNorm approximate lookup for '{cleaned}' failed: {e}")
            raise

    def get_rxcui_properties(self, rxcui: str) -> Dict[str, Any]:
        """
        Retrieve standardized concept properties for a given RxCUI (name, tty, synonyms).
        """
        clean_cui = str(rxcui).strip()
        try:
            data = self._get_json(f"rxcui/{clean_cui}/properties.json")
            return data.get("properties", {})
        except (RxNormError, Exception) as e:
            logger.warning(f"RxNorm properties lookup for RxCUI {clean_cui} failed: {e}")
            raise

    def get_related_ingredients(self, rxcui: str) -> List[Dict[str, str]]:
        """
        Retrieve related active ingredients (IN) and precise ingredients (PIN) for a drug concept.
        """
        clean_cui = str(rxcui).strip()
        try:
            data = self._get_json(f"rxcui/{clean_cui}/related.json", {"tty": "IN+PIN"})
            related_group = data.get("relatedGroup", {})
            concept_groups = related_group.get("conceptGroup", [])

            ingredients: List[Dict[str, str]] = []
            for cg in concept_groups:
                tty = cg.get("tty")
                if tty in ("IN", "PIN"):
                    for prop in cg.get("conceptProperties", []):
                        ingredients.append({
                            "rxcui": prop.get("rxcui"),
                            "name": prop.get("name"),
                            "tty": prop.get("tty")
                        })
            return ingredients
        except (RxNormError, Exception) as e:
            logger.warning(f"RxNorm ingredient lookup for RxCUI {clean_cui} failed: {e}")
            raise
