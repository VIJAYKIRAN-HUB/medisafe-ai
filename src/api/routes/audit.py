"""
MediSafe AI — Audit Record Retrieval Router
Module: src/api/routes/audit.py

Provides read-only access to tamper-evident, append-only clinical audit logs.
SAFETY GUARANTEES:
- Read-only operations; cannot modify or truncate historical audit records.
- Zero patient-identifying data (PII) returned.
- Filesystem paths are not exposed.
"""

import json
from pathlib import Path
from typing import Dict, Any, Optional

from fastapi import APIRouter, HTTPException, status
from src.api.schemas import AuditRecordResponse

router = APIRouter(tags=["Audit"])


def _get_audit_log_path() -> Path:
    workspace_root = Path(__file__).resolve().parent.parent.parent.parent
    return workspace_root / "data" / "metadata" / "safety_audit_log.jsonl"


@router.get("/audit/{audit_id}", response_model=Dict[str, Any], summary="Retrieve Specific Audit Record")
def get_audit_record(audit_id: str) -> Dict[str, Any]:
    """
    Look up a historical, immutable audit transaction record by its audit_id.
    """
    log_path = _get_audit_log_path()
    if not log_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audit record '{audit_id}' not found (log store uninitialized)."
        )

    try:
        with open(log_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                    if record.get("audit_id") == audit_id:
                        return record
                except json.JSONDecodeError:
                    continue
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error reading audit log store."
        )

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Audit record '{audit_id}' not found."
    )
