"""
MediSafe AI — Human Review Queue & Actioning Routes
Module: src/api/routes/review.py
"""

from typing import List, Optional, Dict, Any
import json
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session

from src.db.database import get_db
from src.db.models import User, UserRole, ReviewStatus, ReviewActionType
from src.db.repositories.review_repo import ReviewRepository
from src.db.repositories.audit_repo import AuditRepository
from src.api.auth import get_current_user, require_role

router = APIRouter(prefix="/review", tags=["Review Queue"])


class ReviewActionRequest(BaseModel):
    action: ReviewActionType = Field(description="Review decision: CONFIRMED, DISMISSED, or NEEDS_MORE_INFORMATION")
    notes: Optional[str] = Field(default=None, description="Clinical justification / pharmacist review notes")


class ReviewActionResponse(BaseModel):
    id: str
    reviewer_email: str
    action: str
    notes: Optional[str]
    created_at: str


class ReviewItemDetailResponse(BaseModel):
    id: str
    analysis_id: str
    candidate_id: Optional[str]
    raw_text: str
    status: str
    reason: str
    candidates: List[str]
    source_page: Optional[int]
    review_status: str
    created_at: str
    updated_at: str
    actions: List[ReviewActionResponse] = []


@router.get("", response_model=List[ReviewItemDetailResponse])
def list_review_queue(
    review_status: Optional[ReviewStatus] = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role([UserRole.REVIEWER, UserRole.ADMIN]))
):
    """
    List prescription candidate items awaiting clinical review.
    Authorized for REVIEWER and ADMIN roles only.
    """
    repo = ReviewRepository(db)
    items = repo.list_queue(status=review_status, limit=limit, offset=offset)

    results = []
    for item in items:
        cands = json.loads(item.candidates_json) if item.candidates_json else []
        actions = [
            ReviewActionResponse(
                id=a.id,
                reviewer_email=a.reviewer.email if a.reviewer else "Unknown",
                action=a.action.value,
                notes=a.notes,
                created_at=a.created_at.isoformat()
            )
            for a in item.actions
        ]
        results.append(ReviewItemDetailResponse(
            id=item.id,
            analysis_id=item.analysis_id,
            candidate_id=item.candidate_id,
            raw_text=item.raw_text,
            status=item.status,
            reason=item.reason,
            candidates=cands,
            source_page=item.source_page,
            review_status=item.review_status.value,
            created_at=item.created_at.isoformat(),
            updated_at=item.updated_at.isoformat(),
            actions=actions
        ))
    return results


@router.get("/{review_id}", response_model=ReviewItemDetailResponse)
def get_review_item_detail(
    review_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role([UserRole.REVIEWER, UserRole.ADMIN, UserRole.CLINICIAN]))
):
    """
    Retrieve specific review item detail with action history.
    """
    repo = ReviewRepository(db)
    item = repo.get_by_id(review_id)
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Review item '{review_id}' not found."
        )

    # For Clinicians: verify they own the parent analysis
    if current_user.role == UserRole.CLINICIAN:
        if item.analysis and item.analysis.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. You can only view review items for your own analyses."
            )

    cands = json.loads(item.candidates_json) if item.candidates_json else []
    actions = [
        ReviewActionResponse(
            id=a.id,
            reviewer_email=a.reviewer.email if a.reviewer else "Unknown",
            action=a.action.value,
            notes=a.notes,
            created_at=a.created_at.isoformat()
        )
        for a in item.actions
    ]
    return ReviewItemDetailResponse(
        id=item.id,
        analysis_id=item.analysis_id,
        candidate_id=item.candidate_id,
        raw_text=item.raw_text,
        status=item.status,
        reason=item.reason,
        candidates=cands,
        source_page=item.source_page,
        review_status=item.review_status.value,
        created_at=item.created_at.isoformat(),
        updated_at=item.updated_at.isoformat(),
        actions=actions
    )


@router.post("/{review_id}/action", response_model=ReviewItemDetailResponse)
def record_review_action(
    review_id: str,
    req: ReviewActionRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role([UserRole.REVIEWER, UserRole.ADMIN]))
):
    """
    Record a human clinical review decision.
    IMMUTABILITY GUARANTEE:
    This records an additive decision; the original AI finding remains unchanged.
    """
    review_repo = ReviewRepository(db)
    audit_repo = AuditRepository(db)

    item = review_repo.get_by_id(review_id)
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Review item '{review_id}' not found."
        )

    action_rec = review_repo.record_action(
        review_item_id=review_id,
        reviewer_id=current_user.id,
        action=req.action,
        notes=req.notes
    )

    # Append-only audit record
    audit_repo.record_event(
        event_type="REVIEW_ACTIONED",
        user_id=current_user.id,
        analysis_id=item.analysis_id,
        ip_address=request.client.host if request.client else None,
        metadata={
            "review_item_id": review_id,
            "action": req.action.value,
            "notes": req.notes,
            "reviewer_email": current_user.email
        }
    )
    db.commit()

    # Re-fetch item to return full updated representation
    updated_item = review_repo.get_by_id(review_id)
    cands = json.loads(updated_item.candidates_json) if updated_item.candidates_json else []
    actions = [
        ReviewActionResponse(
            id=a.id,
            reviewer_email=a.reviewer.email if a.reviewer else "Unknown",
            action=a.action.value,
            notes=a.notes,
            created_at=a.created_at.isoformat()
        )
        for a in updated_item.actions
    ]
    return ReviewItemDetailResponse(
        id=updated_item.id,
        analysis_id=updated_item.analysis_id,
        candidate_id=updated_item.candidate_id,
        raw_text=updated_item.raw_text,
        status=updated_item.status,
        reason=updated_item.reason,
        candidates=cands,
        source_page=updated_item.source_page,
        review_status=updated_item.review_status.value,
        created_at=updated_item.created_at.isoformat(),
        updated_at=updated_item.updated_at.isoformat(),
        actions=actions
    )
