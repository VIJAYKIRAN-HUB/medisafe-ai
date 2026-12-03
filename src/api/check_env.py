#!/usr/bin/env python3
"""
MediSafe AI — Phase 6 Backend Environment & Dependency Verifier
Script: src/api/check_env.py
"""

import sys

def check_backend_env():
    print("=" * 60)
    print("MEDISAFE AI — PHASE 6 BACKEND DEPENDENCY CHECK")
    print("=" * 60)
    
    missing = []
    
    # 1. FastAPI
    try:
        import fastapi
        print(f"  [OK] fastapi: {fastapi.__version__}")
    except ImportError:
        missing.append("fastapi>=0.110.0")
        print("  [MISSING] fastapi")

    # 2. Uvicorn
    try:
        import uvicorn
        print(f"  [OK] uvicorn: {uvicorn.__version__}")
    except ImportError:
        missing.append("uvicorn[standard]>=0.28.0")
        print("  [MISSING] uvicorn")

    # 3. Pydantic
    try:
        import pydantic
        print(f"  [OK] pydantic: {pydantic.__version__}")
    except ImportError:
        missing.append("pydantic>=2.6.0")
        print("  [MISSING] pydantic")

    # 4. python-multipart
    try:
        import multipart
        print("  [OK] python-multipart: installed")
    except ImportError:
        missing.append("python-multipart>=0.0.9")
        print("  [MISSING] python-multipart")

    # 5. httpx (for TestClient)
    try:
        import httpx
        print(f"  [OK] httpx: {httpx.__version__}")
    except ImportError:
        missing.append("httpx>=0.27.0")
        print("  [MISSING] httpx")

    print("-" * 60)
    if missing:
        print("To install missing dependencies, run:")
        print(f"  pip install {' '.join(missing)}")
        return False
    else:
        print("All Phase 6 backend dependencies are satisfied!")
        return True

if __name__ == "__main__":
    ok = check_backend_env()
    sys.exit(0 if ok else 1)
