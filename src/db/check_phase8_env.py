#!/usr/bin/env python3
"""
MediSafe AI — Phase 8 Environment & Database Driver Verifier
Script: src/db/check_phase8_env.py
"""

import sys

def check_phase8_env():
    print("=" * 60)
    print("MEDISAFE AI — PHASE 8 PERSISTENCE & AUTH DEPENDENCY CHECK")
    print("=" * 60)
    
    missing = []
    
    # 1. SQLAlchemy
    try:
        import sqlalchemy
        print(f"  [OK] sqlalchemy: {sqlalchemy.__version__}")
    except ImportError:
        missing.append("sqlalchemy>=2.0.0")
        print("  [MISSING] sqlalchemy")

    # 2. Alembic
    try:
        import alembic
        print(f"  [OK] alembic: {alembic.__version__}")
    except ImportError:
        missing.append("alembic>=1.13.0")
        print("  [MISSING] alembic")

    # 3. PostgreSQL drivers (psycopg or psycopg2 or asyncpg)
    pg_found = False
    for pkg in ["psycopg2", "psycopg", "asyncpg"]:
        try:
            m = __import__(pkg)
            print(f"  [OK] {pkg}: installed ({getattr(m, '__version__', 'present')})")
            pg_found = True
            break
        except ImportError:
            pass
    if not pg_found:
        missing.append("psycopg[binary]>=3.1.0")
        print("  [INFO] No PostgreSQL driver (psycopg/psycopg2) installed yet. Recommended: psycopg[binary]")

    # 4. Hashing / Security (bcrypt, argon2, passlib)
    sec_found = False
    for pkg in ["argon2", "bcrypt", "passlib"]:
        try:
            m = __import__(pkg)
            print(f"  [OK] {pkg}: installed")
            sec_found = True
        except ImportError:
            pass
    if not sec_found:
        missing.append("bcrypt>=4.1.0")
        print("  [INFO] No bcrypt/argon2 installed; PBKDF2-HMAC-SHA256 (standard library) or bcrypt can be used.")

    # 5. JWT / Token Auth (pyjwt or python-jose)
    jwt_found = False
    for pkg in ["jwt", "jose"]:
        try:
            m = __import__(pkg)
            print(f"  [OK] {pkg}: installed")
            jwt_found = True
        except ImportError:
            pass
    if not jwt_found:
        missing.append("pyjwt>=2.8.0")
        print("  [INFO] pyjwt/python-jose not found. Recommended: pyjwt>=2.8.0")

    print("-" * 60)
    if missing:
        print("Recommended packages for full production persistence:")
        print(f"  pip install {' '.join(missing)}")
    else:
        print("All Phase 8 core persistence packages are satisfied!")
    return len(missing) == 0

if __name__ == "__main__":
    check_phase8_env()
