"""
MediSafe AI — openFDA PostgreSQL Cache Layer
Module: src/integrations/openfda/cache.py

Manages persistence of FDA openFDA structured labels in the PostgreSQL external_evidence_cache table:
- Configurable TTL (default: 7 days / 604,800 seconds).
- Stale cache retrieval support for API outage resilience.
- Keyed by sanitized medication name, zero patient data stored.
"""

import os
import json
import hashlib
from datetime import datetime, timezone, timedelta
from typing import Optional, Tuple
import logging

from sqlalchemy.orm import Session
from sqlalchemy import select, and_

from src.db.models import ExternalEvidenceCache
from src.integrations.openfda.schemas import OpenFDADrugLabel

logger = logging.getLogger("medisafe.integrations.openfda.cache")

DEFAULT_CACHE_TTL_SECONDS = 7 * 24 * 3600  # 7 days


class OpenFDACache:
    """
    Durable relational cache adapter for openFDA drug labels.
    """

    def __init__(self, db: Optional[Session] = None, ttl_seconds: Optional[int] = None):
        self.db = db
        raw_ttl = ttl_seconds or os.getenv("MEDISAFE_OPENFDA_CACHE_TTL_SECONDS", str(DEFAULT_CACHE_TTL_SECONDS))
        self.ttl_seconds = int(raw_ttl)

    def _sanitize_key(self, key: str) -> str:
        return key.strip().lower()

    def get(self, drug_name: str) -> Tuple[Optional[OpenFDADrugLabel], bool]:
        """
        Retrieve cached openFDA label.
        Returns (label, is_stale).
        """
        if self.db is None:
            return None, False

        clean_key = self._sanitize_key(drug_name)
        try:
            stmt = select(ExternalEvidenceCache).where(
                and_(
                    ExternalEvidenceCache.provider == "OPENFDA",
                    ExternalEvidenceCache.lookup_key == clean_key,
                    ExternalEvidenceCache.evidence_type == "DRUG_LABEL"
                )
            ).order_by(ExternalEvidenceCache.created_at.desc()).limit(1)

            record = self.db.execute(stmt).scalar_one_or_none()
            if not record:
                return None, False

            now = datetime.now(timezone.utc)
            exp = record.expires_at
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)

            is_stale = now > exp
            payload = json.loads(record.payload_json)
            label = OpenFDADrugLabel(**payload)
            if is_stale:
                label.stale = True

            return label, is_stale
        except Exception as e:
            logger.warning(f"Error reading openFDA cache for key '{clean_key}': {e}")
            return None, False

    def set(
        self,
        drug_name: str,
        label: OpenFDADrugLabel,
        ttl_seconds: Optional[int] = None
    ) -> None:
        """
        Persist openFDA label to external_evidence_cache.
        """
        if self.db is None:
            return

        clean_key = self._sanitize_key(drug_name)
        ttl = ttl_seconds if ttl_seconds is not None else self.ttl_seconds
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=ttl)

        payload_dict = label.model_dump()
        payload_str = json.dumps(payload_dict, sort_keys=True)
        payload_hash = hashlib.sha256(payload_str.encode("utf-8")).hexdigest()

        try:
            stmt = select(ExternalEvidenceCache).where(
                and_(
                    ExternalEvidenceCache.provider == "OPENFDA",
                    ExternalEvidenceCache.lookup_key == clean_key,
                    ExternalEvidenceCache.evidence_type == "DRUG_LABEL"
                )
            )
            existing = self.db.execute(stmt).scalar_one_or_none()

            if existing:
                existing.payload_hash = payload_hash
                existing.payload_json = payload_str
                existing.status = label.status
                existing.retrieved_at = now
                existing.expires_at = expires_at
                existing.updated_at = now
            else:
                new_entry = ExternalEvidenceCache(
                    provider="OPENFDA",
                    lookup_key=clean_key,
                    evidence_type="DRUG_LABEL",
                    payload_hash=payload_hash,
                    payload_json=payload_str,
                    status=label.status,
                    retrieved_at=now,
                    expires_at=expires_at,
                    created_at=now,
                    updated_at=now
                )
                self.db.add(new_entry)

            self.db.commit()
        except Exception as e:
            self.db.rollback()
            logger.warning(f"Error persisting openFDA cache for key '{clean_key}': {e}")
