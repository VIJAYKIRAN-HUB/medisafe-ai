"""
MediSafe AI — openFDA Label Evidence Service
Module: src/integrations/openfda/service.py

Orchestrates openFDA label retrieval, structured evidence extraction,
concise text bounding, and PostgreSQL caching.
"""

from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
import logging

from sqlalchemy.orm import Session

from src.integrations.openfda.client import OpenFDAClient
from src.integrations.openfda.cache import OpenFDACache
from src.integrations.openfda.schemas import (
    OpenFDADrugLabel,
    OpenFDALabelEvidence,
    EvidenceType
)
from src.integrations.openfda.exceptions import (
    OpenFDARateLimitError,
    OpenFDATimeoutError,
    OpenFDAConnectionError,
    OpenFDAError
)

logger = logging.getLogger("medisafe.integrations.openfda.service")

MAX_SECTION_CHARS = 600  # Cap excerpt length per clinical section


class OpenFDAService:
    """
    High-level service for structured FDA drug labeling and interaction evidence.
    """

    def __init__(
        self,
        client: Optional[OpenFDAClient] = None,
        db: Optional[Session] = None
    ):
        self.client = client or OpenFDAClient()
        self.cache = OpenFDACache(db=db)

    def _truncate_excerpts(self, raw_list: Any) -> List[str]:
        """Convert list or string to bounded clean text excerpts."""
        if not raw_list:
            return []
        if isinstance(raw_list, str):
            raw_list = [raw_list]

        excerpts = []
        for item in raw_list:
            text = self.client._clean_text(str(item))
            if not text:
                continue
            if len(text) > MAX_SECTION_CHARS:
                text = text[:MAX_SECTION_CHARS].rstrip() + "... [truncated for brevity]"
            excerpts.append(text)
        return excerpts

    def get_drug_label(
        self,
        drug_name: str,
        force_refresh: bool = False
    ) -> OpenFDADrugLabel:
        """
        Retrieve structured labeling for a medication from openFDA.
        Guarantees non-blocking execution: API outages fall back safely.
        """
        clean_name = drug_name.strip()
        now_iso = datetime.now(timezone.utc).isoformat()

        if not clean_name:
            return OpenFDADrugLabel(
                drug_name="",
                retrieved_at=now_iso,
                status="LIVE_EVIDENCE_NOT_FOUND"
            )

        # 1. Check PostgreSQL cache
        cached_label, is_stale = self.cache.get(clean_name)
        if cached_label and not is_stale and not force_refresh:
            logger.info(f"openFDA cache hit for '{clean_name}' (status: {cached_label.status})")
            return cached_label

        stale_fallback = cached_label if cached_label else None

        # 2. Query openFDA API
        try:
            raw_result = self.client.get_label_by_name(clean_name)
            if not raw_result:
                # 404 / No matching label in openFDA
                label = OpenFDADrugLabel(
                    drug_name=clean_name,
                    status="LIVE_EVIDENCE_NOT_FOUND",
                    retrieved_at=now_iso
                )
                self.cache.set(clean_name, label, ttl_seconds=86400)  # Cache negative for 1 day
                return label

            # Parse openFDA fields
            openfda_meta = raw_result.get("openfda", {})
            generic_names = openfda_meta.get("generic_name", [])
            brand_names = openfda_meta.get("brand_name", [])
            substances = openfda_meta.get("substance_name", [])
            spl_set_id = openfda_meta.get("spl_set_id", [""])[0] if openfda_meta.get("spl_set_id") else None
            spl_id = openfda_meta.get("spl_id", [""])[0] if openfda_meta.get("spl_id") else None

            boxed = self._truncate_excerpts(raw_result.get("boxed_warning"))
            contra = self._truncate_excerpts(raw_result.get("contraindications"))
            interactions = self._truncate_excerpts(raw_result.get("drug_interactions"))
            warnings = self._truncate_excerpts(raw_result.get("warnings_and_cautions") or raw_result.get("warnings"))
            adverse = self._truncate_excerpts(raw_result.get("adverse_reactions"))

            source_url = f"https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid={spl_set_id}" if spl_set_id else None

            label = OpenFDADrugLabel(
                drug_name=clean_name,
                generic_name=generic_names[0] if generic_names else None,
                brand_name=brand_names[0] if brand_names else None,
                active_ingredients=substances if substances else generic_names,
                set_id=spl_set_id,
                spl_id=spl_id,
                boxed_warnings=boxed,
                contraindications=contra,
                drug_interactions=interactions,
                warnings_and_cautions=warnings,
                adverse_reactions=adverse,
                status="LIVE_EVIDENCE_FOUND",
                source_url=source_url,
                retrieved_at=now_iso
            )
            self.cache.set(clean_name, label)
            return label

        except OpenFDARateLimitError as rle:
            logger.warning(f"openFDA rate limited for '{clean_name}': {rle}")
            if stale_fallback:
                stale_fallback.stale = True
                stale_fallback.live_refresh_failed = True
                return stale_fallback
            return OpenFDADrugLabel(
                drug_name=clean_name,
                status="RATE_LIMITED",
                retrieved_at=now_iso,
                live_refresh_failed=True
            )
        except (OpenFDATimeoutError, OpenFDAConnectionError, OpenFDAError, Exception) as api_err:
            logger.warning(f"openFDA query failed for '{clean_name}': {api_err}")
            if stale_fallback:
                stale_fallback.stale = True
                stale_fallback.live_refresh_failed = True
                return stale_fallback
            return OpenFDADrugLabel(
                drug_name=clean_name,
                status="API_UNAVAILABLE",
                retrieved_at=now_iso,
                live_refresh_failed=True
            )
