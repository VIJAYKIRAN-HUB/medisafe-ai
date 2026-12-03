"""
MediSafe AI — Audit Repository
Module: src/db/repositories/audit_repo.py
"""

import json
import logging
from typing import List, Optional, Dict, Any
from pathlib import Path
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from sqlalchemy import select

from src.db.models import AuditEvent

logger = logging.getLogger("medisafe.audit")


def _get_audit_log_path() -> Path:
    workspace_root = Path(__file__).resolve().parent.parent.parent.parent
    return workspace_root / "data" / "metadata" / "safety_audit_log.jsonl"


class AuditRepository:
    def __init__(self, session: Session):
        self.session = session

    def record_event(
        self,
        event_type: str,
        user_id: Optional[str] = None,
        analysis_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> AuditEvent:
        """
        Record an immutable append-only audit event in PostgreSQL.
        Also dual-writes to the file audit log for tamper-evident compliance.
        """
        meta_json = json.dumps(metadata) if metadata else None

        event = AuditEvent(
            event_type=event_type,
            user_id=user_id,
            analysis_id=analysis_id,
            ip_address=ip_address,
            metadata_json=meta_json,
            timestamp_utc=datetime.now(timezone.utc)
        )
        self.session.add(event)
        self.session.flush()

        # Dual-write to append-only JSONL file store
        try:
            log_path = _get_audit_log_path()
            log_path.parent.mkdir(parents=True, exist_ok=True)
            record_dict = {
                "audit_id": event.event_id,
                "timestamp_utc": event.timestamp_utc.isoformat(),
                "event_type": event_type,
                "user_id": user_id,
                "analysis_id": analysis_id,
                "ip_address": ip_address,
                "metadata": metadata or {}
            }
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record_dict) + "\n")
        except Exception as e:
            logger.warning(f"Dual-write to audit log file failed: {e}")

        return event

    def list_events(
        self,
        analysis_id: Optional[str] = None,
        user_id: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[AuditEvent]:
        """List audit events in descending chronological order."""
        stmt = select(AuditEvent).order_by(AuditEvent.timestamp_utc.desc())
        if analysis_id is not None:
            stmt = stmt.where(AuditEvent.analysis_id == analysis_id)
        if user_id is not None:
            stmt = stmt.where(AuditEvent.user_id == user_id)
        stmt = stmt.limit(limit).offset(offset)
        return list(self.session.execute(stmt).scalars().all())

    def get_by_event_id(self, event_id: str) -> Optional[AuditEvent]:
        """Look up event by UUID event_id."""
        stmt = select(AuditEvent).where(AuditEvent.event_id == event_id)
        return self.session.execute(stmt).scalar_one_or_none()
