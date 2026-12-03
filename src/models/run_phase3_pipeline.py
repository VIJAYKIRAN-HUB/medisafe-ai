#!/usr/bin/env python3
"""
MediSafe AI — Phase 3 Master Pipeline Runner
Script: src/models/run_phase3_pipeline.py

Executes end-to-end Phase 3 in strict sequential order:
1. Phase 3.0: Pre-training Data & Feature Audit (audit_phase3_data.py)
2. Phase 3.1 & 3.2: Baseline Model Training Suite (train_phase3.py)
3. Phase 3.3: Threshold Analysis on Validation Fold (threshold_analysis_phase3.py)
4. Phase 3.4, 3.5, 3.6, 3.8, 3.9: Final Test Evaluation & Manifest (evaluate_phase3.py)
5. Phase 3.7: In-Depth Clinical Error Analysis (error_analysis_phase3.py)
6. Phase 3.10: Formal Validation Gate Suite (validate_phase3.py)
"""

import sys
import subprocess
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
MODELS_DIR = WORKSPACE_ROOT / "src" / "models"


def run_step(step_name: str, script_name: str):
    print("\n" + "=" * 80)
    print(f"EXECUTING: {step_name} ({script_name})")
    print("=" * 80)

    script_path = MODELS_DIR / script_name
    if not script_path.exists():
        print(f"❌ Error: Script not found: {script_path}")
        sys.exit(1)

    cmd = [sys.executable, str(script_path)]
    result = subprocess.run(cmd, cwd=str(WORKSPACE_ROOT))

    if result.returncode != 0:
        print(f"\n❌ FAILED: {step_name} exited with code {result.returncode}")
        sys.exit(result.returncode)
    else:
        print(f"\n✅ PASSED: {step_name}")


def main():
    print("*" * 80)
    print("MediSafe AI — Phase 3 End-to-End ML Experimentation Pipeline")
    print("*" * 80)

    # 1. Pre-training Audit
    run_step("Phase 3.0: Pre-Training Data & Feature Audit", "audit_phase3_data.py")

    # 2. Baseline Model Suite Training
    run_step("Phase 3.1 & 3.2: Baseline Model Training Suite", "train_phase3.py")

    # 3. Operating Threshold Tuning
    run_step("Phase 3.3: Validation Operating Threshold Analysis", "threshold_analysis_phase3.py")

    # 4. Final Test & Cold-Start Evaluation
    run_step("Phase 3.4, 3.5, 3.6, 3.8, 3.9: Final Evaluation & Manifest", "evaluate_phase3.py")

    # 5. Clinical Error Analysis
    run_step("Phase 3.7: In-Depth Error Analysis", "error_analysis_phase3.py")

    # 6. Formal Validation Gate
    run_step("Phase 3.10: Formal Phase 3 Validation Suite", "validate_phase3.py")

    print("\n" + "*" * 80)
    print("🎉 ALL PHASE 3 STEPS COMPLETED AND VALIDATED SUCCESSFULLY!")
    print("*" * 80)


if __name__ == "__main__":
    main()
