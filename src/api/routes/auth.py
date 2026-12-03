"""
MediSafe AI — Authentication & User Management Routes
Module: src/api/routes/auth.py
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session

from src.db.database import get_db
from src.db.models import User, UserRole
from src.db.repositories.user_repo import UserRepository
from src.db.repositories.audit_repo import AuditRepository
from src.api.auth import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
    require_role
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

EMAIL_REGEX = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class RegisterRequest(BaseModel):
    email: str = Field(pattern=EMAIL_REGEX, description="Clinical user email address")
    password: str = Field(min_length=8, description="Secure password (minimum 8 characters)")
    role: UserRole = Field(default=UserRole.CLINICIAN, description="User role tier")


class LoginRequest(BaseModel):
    email: str = Field(pattern=EMAIL_REGEX, description="User email address")
    password: str = Field(description="Account password")


class UserProfileResponse(BaseModel):
    id: str
    email: str
    role: str
    is_active: bool
    created_at: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse


@router.post("/register", response_model=UserProfileResponse, status_code=status.HTTP_201_CREATED)
def register(
    req: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Register a new clinical user account.
    Passwords are cryptographically salted and hashed.
    """
    user_repo = UserRepository(db)
    audit_repo = AuditRepository(db)

    existing = user_repo.get_by_email(req.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An account with email '{req.email}' already exists."
        )

    pw_hash = hash_password(req.password)
    user = user_repo.create(
        email=req.email,
        password_hash=pw_hash,
        role=req.role,
        is_active=True
    )
    db.commit()

    # Log audit event
    audit_repo.record_event(
        event_type="USER_REGISTERED",
        user_id=user.id,
        ip_address=request.client.host if request.client else None,
        metadata={"email": user.email, "role": user.role.value}
    )
    db.commit()

    return UserProfileResponse(
        id=user.id,
        email=user.email,
        role=user.role.value,
        is_active=user.is_active,
        created_at=user.created_at.isoformat()
    )


@router.post("/login", response_model=TokenResponse)
def login(
    req: LoginRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Authenticate user credentials and issue a signed JWT access token.
    Never exposes password hashes or logs plaintext passwords.
    """
    user_repo = UserRepository(db)
    audit_repo = AuditRepository(db)
    client_ip = request.client.host if request.client else None

    user = user_repo.get_by_email(req.email)
    if not user or not verify_password(req.password, user.password_hash):
        # Audit failed login
        audit_repo.record_event(
            event_type="AUTH_FAILURE",
            user_id=user.id if user else None,
            ip_address=client_ip,
            metadata={"attempted_email": req.email}
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    if not user.is_active:
        audit_repo.record_event(
            event_type="AUTH_FAILURE_DEACTIVATED",
            user_id=user.id,
            ip_address=client_ip,
            metadata={"email": user.email}
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is currently inactive. Contact your administrator."
        )

    token = create_access_token(user)

    # Audit successful login
    audit_repo.record_event(
        event_type="AUTH_LOGIN",
        user_id=user.id,
        ip_address=client_ip,
        metadata={"email": user.email, "role": user.role.value}
    )
    db.commit()

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserProfileResponse(
            id=user.id,
            email=user.email,
            role=user.role.value,
            is_active=user.is_active,
            created_at=user.created_at.isoformat()
        )
    )


@router.get("/me", response_model=UserProfileResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """Retrieve profile of the currently authenticated user."""
    return UserProfileResponse(
        id=current_user.id,
        email=current_user.email,
        role=current_user.role.value,
        is_active=current_user.is_active,
        created_at=current_user.created_at.isoformat()
    )


@router.get("/users", response_model=List[UserProfileResponse])
def list_users(
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_role([UserRole.ADMIN]))
):
    """Admin-only endpoint to list all registered users."""
    user_repo = UserRepository(db)
    users = user_repo.list_all()
    return [
        UserProfileResponse(
            id=u.id,
            email=u.email,
            role=u.role.value,
            is_active=u.is_active,
            created_at=u.created_at.isoformat()
        )
        for u in users
    ]
