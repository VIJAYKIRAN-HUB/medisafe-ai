"""
MediSafe AI — User Repository
Module: src/db/repositories/user_repo.py
"""

from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select

from src.db.models import User, UserRole


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def create(
        self,
        email: str,
        password_hash: str,
        role: UserRole = UserRole.CLINICIAN,
        is_active: bool = True
    ) -> User:
        """Create and persist a new user."""
        user = User(
            email=email.strip().lower(),
            password_hash=password_hash,
            role=role,
            is_active=is_active
        )
        self.session.add(user)
        self.session.flush()
        return user

    def get_by_id(self, user_id: str) -> Optional[User]:
        """Look up user by UUID primary key."""
        stmt = select(User).where(User.id == user_id)
        return self.session.execute(stmt).scalar_one_or_none()

    def get_by_email(self, email: str) -> Optional[User]:
        """Look up user by email address."""
        stmt = select(User).where(User.email == email.strip().lower())
        return self.session.execute(stmt).scalar_one_or_none()

    def list_all(self, limit: int = 100, offset: int = 0) -> List[User]:
        """List registered users."""
        stmt = select(User).order_by(User.created_at.desc()).limit(limit).offset(offset)
        return list(self.session.execute(stmt).scalars().all())

    def update_role(self, user_id: str, new_role: UserRole) -> Optional[User]:
        """Update role for an existing user."""
        user = self.get_by_id(user_id)
        if user:
            user.role = new_role
            self.session.flush()
        return user

    def set_active(self, user_id: str, is_active: bool) -> Optional[User]:
        """Activate or deactivate user account."""
        user = self.get_by_id(user_id)
        if user:
            user.is_active = is_active
            self.session.flush()
        return user
