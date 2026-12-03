"""
MediSafe AI — Review Repository
Module: src/db/repositories/review_repo.py
"""

from typing import List, Optional
from datetime import datetime, timezone
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select

from src.db.models import (
    ReviewItem,
    ReviewAction,
    ReviewStatus,
    ReviewActionType,
    Analysis
)


class ReviewRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_queue(
        self,
        status: Optional[ReviewStatus] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[ReviewItem]:
        """List items awaiting clinical review."""
        stmt = (
            select(ReviewItem)
            .order_by(ReviewItem.created_at.desc())
            .options(
                selectinload(ReviewItem.analysis),
                selectinload(ReviewItem.actions).selectinload(ReviewAction.reviewer)
            )
            .limit(limit)
            .offset(offset)
        )
        if status is not None:
            stmt = stmt.where(ReviewItem.review_status == status)
        return list(self.session.execute(stmt).scalars().all())

    def get_by_id(self, item_id: str) -> Optional[ReviewItem]:
        """Retrieve review item with parent analysis and review action history."""
        stmt = (
            select(ReviewItem)
            .where(ReviewItem.id == item_id)
            .options(
                selectinload(ReviewItem.analysis),
                selectinload(ReviewItem.actions).selectinload(ReviewAction.reviewer)
            )
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def record_action(
        self,
        review_item_id: str,
        reviewer_id: str,
        action: ReviewActionType,
        notes: Optional[str] = None
    ) -> ReviewAction:
        """
        Record a human review action.
        NON-DESTRUCTIVE CLINICAL INVARIANT:
        The action is recorded additively; the original AI finding remains immutable.
        """
        item = self.get_by_id(review_item_id)
        if not item:
            raise ValueError(f"Review item '{review_item_id}' does not exist.")

        action_rec = ReviewAction(
            review_item_id=review_item_id,
            reviewer_id=reviewer_id,
            action=action,
            notes=notes
        )
        self.session.add(action_rec)

        # Update item status
        item.review_status = ReviewStatus.REVIEWED
        item.updated_at = datetime.now(timezone.utc)
        self.session.flush()
        return action_rec
