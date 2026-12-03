"""
MediSafe AI — Authentication & Role-Based Authorization Service
Module: src/api/auth.py

Implements:
1. Cryptographic password hashing (PBKDF2-HMAC-SHA256 with salt & bcrypt compatibility).
2. Short-lived signed JWT bearer tokens.
3. Strict Role-Based Access Control (ADMIN, CLINICIAN, REVIEWER).
4. FastAPI security dependencies.
"""

import os
import time
import json
import base64
import hmac
import hashlib
import secrets
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from src.db.database import get_db
from src.db.models import User, UserRole
from src.db.repositories.user_repo import UserRepository

# Configuration
AUTH_SECRET = os.getenv("MEDISAFE_AUTH_SECRET", "medisafe-ai-development-auth-secret-key-change-in-prod-3849102")
TOKEN_EXPIRATION_MINUTES = int(os.getenv("MEDISAFE_TOKEN_EXPIRE_MINUTES", "480"))  # 8 hours
HASH_ITERATIONS = 310_000

security_scheme = HTTPBearer(auto_error=False)


# =============================================================================
# Password Hashing & Verification
# =============================================================================

def hash_password(password: str) -> str:
    """
    Hash password using PBKDF2-HMAC-SHA256 with a unique 16-byte random salt.
    Format: pbkdf2_sha256$<iterations>$<salt_hex>$<hash_hex>
    """
    if not password:
        raise ValueError("Password cannot be empty.")
    salt = secrets.token_bytes(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, HASH_ITERATIONS)
    return f"pbkdf2_sha256${HASH_ITERATIONS}${salt.hex()}${key.hex()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify password against stored hash with constant-time comparison."""
    if not plain_password or not hashed_password:
        return False

    try:
        parts = hashed_password.split("$")
        if len(parts) == 4 and parts[0] == "pbkdf2_sha256":
            iterations = int(parts[1])
            salt = bytes.fromhex(parts[2])
            expected_key = bytes.fromhex(parts[3])
            actual_key = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, iterations)
            return hmac.compare_digest(expected_key, actual_key)
        elif hashed_password.startswith("$2b$") or hashed_password.startswith("$2a$"):
            # Optional bcrypt fallback if user hashes come from bcrypt
            import bcrypt
            return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False
    return False


# =============================================================================
# JWT Token Creation & Verification (HMAC-SHA256)
# =============================================================================

def _b64encode_json(data: Dict[str, Any]) -> str:
    s = json.dumps(data, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(s).decode("utf-8").rstrip("=")


def _b64decode_json(b64_str: str) -> Dict[str, Any]:
    padding = "=" * (4 - (len(b64_str) % 4)) if len(b64_str) % 4 != 0 else ""
    raw = base64.urlsafe_b64decode((b64_str + padding).encode("utf-8"))
    return json.loads(raw.decode("utf-8"))


def create_access_token(user: User, expires_delta: Optional[timedelta] = None) -> str:
    """Issue a signed JWT access token for a user."""
    delta = expires_delta or timedelta(minutes=TOKEN_EXPIRATION_MINUTES)
    exp = int(time.time() + delta.total_seconds())

    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user.id,
        "email": user.email,
        "role": user.role.value if hasattr(user.role, "value") else str(user.role),
        "exp": exp,
        "iat": int(time.time())
    }

    hdr_b64 = _b64encode_json(header)
    payload_b64 = _b64encode_json(payload)
    signature_input = f"{hdr_b64}.{payload_b64}".encode("utf-8")

    sig = hmac.new(AUTH_SECRET.encode("utf-8"), signature_input, hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("utf-8").rstrip("=")

    return f"{hdr_b64}.{payload_b64}.{sig_b64}"


def verify_access_token(token: str) -> Dict[str, Any]:
    """Validate token signature and expiration, returning decoded payload."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token structure."
            )

        hdr_b64, payload_b64, sig_b64 = parts
        signature_input = f"{hdr_b64}.{payload_b64}".encode("utf-8")
        expected_sig = hmac.new(AUTH_SECRET.encode("utf-8"), signature_input, hashlib.sha256).digest()
        
        padding = "=" * (4 - (len(sig_b64) % 4)) if len(sig_b64) % 4 != 0 else ""
        actual_sig = base64.urlsafe_b64decode((sig_b64 + padding).encode("utf-8"))

        if not hmac.compare_digest(expected_sig, actual_sig):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token signature verification failed."
            )

        payload = _b64decode_json(payload_b64)
        if "exp" in payload and payload["exp"] < time.time():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has expired. Please log in again."
            )

        return payload
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials."
        )


# =============================================================================
# FastAPI Dependencies & RBAC Guards
# =============================================================================

def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db)
) -> User:
    """Dependency that enforces a valid authenticated user."""
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please provide a Bearer token.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    payload = verify_access_token(credentials.credentials)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload.")

    repo = UserRepository(db)
    user = repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account no longer exists.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is deactivated.")

    return user


def get_optional_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db)
) -> Optional[User]:
    """Dependency that extracts user if Bearer token is present, otherwise returns None."""
    if not credentials or not credentials.credentials:
        return None
    try:
        payload = verify_access_token(credentials.credentials)
        user_id = payload.get("sub")
        if user_id:
            repo = UserRepository(db)
            return repo.get_by_id(user_id)
    except Exception:
        pass
    return None


def require_role(allowed_roles: List[UserRole]):
    """Role-Based Access Control dependency factory."""
    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Requires one of roles: {[r.value for r in allowed_roles]}."
            )
        return current_user
    return role_checker
