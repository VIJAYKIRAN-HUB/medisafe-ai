"""
MediSafe AI — Phase 5 Environment & Dependency Probe
Script: src/ocr/probe_env.py

Inspects available packages for OCR, image processing, PDF processing, and hardware acceleration.
"""

import sys
import json
import shutil
from pathlib import Path

def probe():
    results = {
        "python_version": sys.version,
        "platform": sys.platform,
        "dependencies": {},
        "binaries": {},
        "gpu": {}
    }

    # Packages to probe
    packages = [
        "PIL",
        "cv2",
        "pytesseract",
        "paddleocr",
        "easyocr",
        "pypdf",
        "PyPDF2",
        "pdfplumber",
        "fitz",
        "torch",
        "sklearn",
        "numpy",
        "joblib",
        "xgboost"
    ]

    for pkg in packages:
        try:
            mod = __import__(pkg)
            version = getattr(mod, "__version__", "installed (no __version__)")
            results["dependencies"][pkg] = {"installed": True, "version": str(version)}
        except ImportError:
            results["dependencies"][pkg] = {"installed": False, "version": None}
        except Exception as e:
            results["dependencies"][pkg] = {"installed": False, "error": str(e)}

    # System binaries to probe
    binaries = ["tesseract", "pdftoppm", "pdfimages", "ffmpeg"]
    for b in binaries:
        path = shutil.which(b)
        results["binaries"][b] = {"available": path is not None, "path": path}

    # GPU probe
    try:
        import torch
        results["gpu"]["torch_cuda_available"] = torch.cuda.is_available()
        results["gpu"]["device_count"] = torch.cuda.device_count() if torch.cuda.is_available() else 0
        if torch.cuda.is_available():
            results["gpu"]["device_name"] = torch.cuda.get_device_name(0)
    except Exception:
        results["gpu"]["torch_cuda_available"] = False
        results["gpu"]["device_count"] = 0

    output_path = Path(__file__).resolve().parent.parent.parent / "reports" / "env_probe.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print("Probe completed. Results written to:", output_path)
    for pkg, info in results["dependencies"].items():
        status = "AVAILABLE (" + str(info.get("version")) + ")" if info["installed"] else "NOT FOUND"
        print(f"  {pkg:15s}: {status}")
    print("\nBinaries:")
    for b, info in results["binaries"].items():
        status = "AVAILABLE at " + str(info["path"]) if info["available"] else "NOT FOUND"
        print(f"  {b:15s}: {status}")
    print("\nGPU:")
    for k, v in results["gpu"].items():
        print(f"  {k:22s}: {v}")

if __name__ == "__main__":
    probe()
