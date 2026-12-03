"""
MediSafe AI — RxNorm PostgreSQL Cache Layer
Module: src/integrations/rxnorm/cache.py

Manages persistence of NLM RxNorm concepts in the PostgreSQL external_drug_identity_cache table:
- Configurable TTL (default: 7 days / 604,800 seconds).
- Graceful stale cache retrieval for outage resilience.
- Zero patient context storage: keyed strictly by sanitized medication names.
"""

import os
import json
import hashlib
from datetime import datetime, timezone, timedelta
from typing import Optional, Tuple
import logging

from sqlalchemy.orm import Session
from sqlalchemy import select, and_

from src.db.models import ExternalDrugIdentityCache
from src.integrations.rxnorm.schemas import RxNormMedication, RxNormResolutionStatus

logger = logging.getLogger("medisafe.integrations.rxnorm.cache")

DEFAULT_CACHE_TTL_SECONDS = 7 * 24 * 3600  # 7 days


class RxNormCache:
    """
    Durable relational cache adapter for RxNorm concepts.
    """

    def __init__(self, db: Optional[Session] = None, ttl_seconds: Optional[int] = None):
        self.db = db
        raw_ttl = ttl_seconds or os.getenv("MEDISAFE_RXNORM_CACHE_TTL_SECONDS", str(DEFAULT_CACHE_TTL_SECONDS))
        self.ttl_seconds = int(raw_ttl)

    def _sanitize_key(self, key: str) -> str:
        """Produce deterministic lowercase key."""
        return key.strip().lower()

    def get(self, lookup_key: str) -> Tuple[Optional[RxNormMedication], bool]:
        """
        Retrieve cached RxNorm result.
        Returns:
            (medication, is_stale)
            - If fresh: (medication, False)
            - If expired/stale: (medication, True)
            - If not found or DB unavailable: (None, False)
        """
        if self.db is None:
            return None, False

        clean_key = self._sanitize_key(lookup_key)
        try:
            stmt = select(ExternalDrugIdentityCache).where(
                and_(
                    ExternalDrugIdentityCache.provider == "RXNORM",
                    ExternalDrugIdentityCache.lookup_key == clean_key
                )
            ).order_by(ExternalDrugIdentityCache.created_at.desc()).limit(1)

            record = self.db.execute(stmt).scalar_one_or_none()
            if not record:
                return None, False

            now = datetime.now(timezone.utc)
            # Ensure expires_at has timezone awareness
            exp = record.expires_at
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)

            is_stale = now > exp
            payload = json.loads(record.payload_json)
            med = RxNormMedication(**payload)
            if is_stale:
                med.stale = True

            return med, is_stale
        except Exception as e:
            logger.warning(f"Error reading RxNorm cache for key '{clean_key}': {e}")
            return None, False

    def set(
        self,
        lookup_key: str,
        medication: RxNormMedication,
        ttl_seconds: Optional[int] = None
    ) -> None:
        """
        Insert or update cached RxNorm record with TTL.
        """
        if self.db is None:
            return

        clean_key = self._sanitize_key(lookup_key)
        ttl = ttl_seconds if ttl_seconds is not None else self.ttl_seconds
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=ttl)

        payload_dict = medication.model_dump()
        payload_str = json.dumps(payload_dict, sort_keys=True)
        payload_hash = hashlib.sha256(payload_str.encode("utf-8")).hexdigest()

        try:
            # Check existing entry
            stmt = select(ExternalDrugIdentityCache).where(
                and_(
                    ExternalDrugIdentityCache.provider == "RXNORM",
                    ExternalDrugIdentityCache.lookup_key == clean_key
                )
            )
            existing = self.db.execute(stmt).scalar_one_or_none()

            if existing:
                existing.normalized_name = medication.normalized_name
                existing.external_id = medication.rxcui
                existing.payload_hash = payload_hash
                existing.payload_json = payload_str
                existing.status = medication.resolution_status.value
                existing.retrieved_at = now
                existing.expires_at = expires_at
                existing.updated_at = now
            else:
                new_entry = ExternalDrugIdentityCache(
                    provider="RXNORM",
                    lookup_key=clean_key,
                    normalized_name=medication.normalized_name,
                    external_id=medication.rxcui,
                    payload_hash=payload_hash,
                    payload_json=payload_str,
                    status=medication.resolution_status.value,
                    retrieved_at=now,
                    expires_at=expires_at,
                    created_at=now,
                    updated_at=now
                )
                self.db.add(new_entry)

            self.db.commit()
        except Exception as e:
            self.db.rollback()
            logger.warning(f"Error persisting RxNorm cache for key '{clean_key}': {e}")
