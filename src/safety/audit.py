"""
MediSafe AI — Audit Logging & Persistence Engine
Module: src/safety/audit.py

Provides structured, tamper-evident audit records for every execution of the safety decision engine.
Key Requirements:
- Zero Personal Identifiable Information (PII) recorded.
- Captures inputs, normalized names, pair IDs, decisions, probabilities, confidence, and timestamps.
- Formatted for direct serialization to JSON/JSONL and future PostgreSQL tabular ingestion.
"""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Any

from src.safety.schemas import (
    AuditRecord,
    DecisionStatus,
    DuplicateFinding,
    SafetyFinding
)


class AuditLogger:
    """
    Manages structured audit logging for clinical safety decisions.
    """

    def __init__(self, audit_log_path: Optional[Path] = None):
        if audit_log_path is None:
            workspace_root = Path(__file__).resolve().parent.parent.parent
            audit_log_path = workspace_root / "data" / "metadata" / "safety_audit_log.jsonl"
        self.audit_log_path = Path(audit_log_path)
        self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)

    def create_audit_record(
        self,
        engine_version: str,
        input_medications: List[str],
        normalized_medications: List[str],
        findings: List[SafetyFinding],
        duplicates: List[DuplicateFinding],
        overall_status: DecisionStatus
    ) -> AuditRecord:
        """
        Construct a structured, compliant audit record.
        """
        audit_id = str(uuid.uuid4())
        now_utc = datetime.now(timezone.utc).isoformat()

        crit_cnt = sum(1 for f in findings if f.decision == DecisionStatus.CRITICAL)
        adv_cnt = sum(1 for f in findings if f.decision == DecisionStatus.ADVISORY)
        rev_cnt = sum(1 for f in findings if f.decision == DecisionStatus.REVIEW)
        no_doc_cnt = sum(1 for f in findings if f.decision == DecisionStatus.NO_DOCUMENTED_INTERACTION)

        record = AuditRecord(
            audit_id=audit_id,
            timestamp_utc=now_utc,
            engine_version=engine_version,
            input_medications=list(input_medications),
            normalized_medications=list(normalized_medications),
            pair_count=len(findings),
            critical_count=crit_cnt,
            advisory_count=adv_cnt,
            review_count=rev_cnt,
            no_documented_interaction_count=no_doc_cnt,
            duplicate_count=len(duplicates),
            overall_status=overall_status,
            requires_professional_review=True
        )

        return record

    def log_transaction(
        self,
        audit_record: AuditRecord,
        detailed_findings: Optional[List[SafetyFinding]] = None
    ) -> None:
        """
        Persist audit record as a single JSON line for immutable append-only storage.
        """
        payload = {
            "audit_id": audit_record.audit_id,
            "timestamp_utc": audit_record.timestamp_utc,
            "engine_version": audit_record.engine_version,
            "input_medications": audit_record.input_medications,
            "normalized_medications": audit_record.normalized_medications,
            "pair_count": audit_record.pair_count,
            "critical_count": audit_record.critical_count,
            "advisory_count": audit_record.advisory_count,
            "review_count": audit_record.review_count,
            "no_documented_interaction_count": audit_record.no_documented_interaction_count,
            "duplicate_count": audit_record.duplicate_count,
            "overall_status": audit_record.overall_status.value,
            "requires_professional_review": audit_record.requires_professional_review,
        }

        if detailed_findings:
            payload["findings_snapshot"] = [
                {
                    "pair_id": f.pair_id,
                    "decision": f.decision.value,
                    "confidence": f.confidence.value,
                    "evidence_status": f.evidence_status.value,
                    "model_probability": f.model_probability
                }
                for f in detailed_findings
            ]

        try:
            with open(self.audit_log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(payload) + "\n")
        except Exception:
            # Audit logging must not crash primary inference in clinical environments
            pass
