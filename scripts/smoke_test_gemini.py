"""
MediSafe AI — Phase D: Single Controlled Real Gemini API Smoke Test
Script: scripts/smoke_test_gemini.py

Strict Clinical & Security Invariants:
1. Zero API key leakage in logs, console, or reports.
2. Exactly ONE real Gemini API call.
3. No modification of frozen Phase 4 SafetyEngine or findings.
4. Full structured validation of Pydantic schemas and agreement telemetry.
5. On failure, Gemini assessment and agreement are null, source is PHASE4_FALLBACK.
6. Monotonic latency measurement including timeout duration.
"""

import sys
import os
import time
import json
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def load_env_file(env_path: Path):
    """Load environment variables from .env if present."""
    if not env_path.exists():
        return False
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k not in os.environ:
                    os.environ[k] = v
    return True


def run_smoke_test():
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        print("ERROR: .env file does not exist at project root.")
        print("STATUS: GEMINI_API_KEY NOT CONFIGURED")
        sys.exit(1)

    load_env_file(env_path)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        print("ERROR: GEMINI_API_KEY is empty or placeholder in .env.")
        print("STATUS: GEMINI_API_KEY NOT CONFIGURED")
        sys.exit(1)

    gemini_enabled = os.getenv("GEMINI_ENABLED", "true").lower() in ("true", "1", "yes")
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    timeout_sec = float(os.getenv("GEMINI_TIMEOUT_SECONDS", "15.0"))
    max_retries = int(os.getenv("GEMINI_MAX_RETRIES", "1"))

    if not gemini_enabled:
        print("ERROR: GEMINI_ENABLED is set to false in .env.")
        sys.exit(1)

    # 1. Initialize Phase 4 SafetyEngine and analyze non-patient test pair
    print("=" * 70)
    print("MEDISAFE AI — PHASE D: LIVE GEMINI API CONTROLLED SMOKE TEST")
    print("=" * 70)
    print(f"Target Model:            {gemini_model}")
    print(f"Configured Timeout:      {timeout_sec}s")
    print(f"Configured Max Retries:  {max_retries}")
    print("Testing Clinical Pair:   Warfarin (anticoagulant) + Amiodarone (antiarrhythmic)")
    print("-" * 70)

    from src.safety.safety_engine import SafetyEngine
    from src.integrations.gemini.service import GeminiService
    from src.integrations.gemini.client import GeminiClient
    from src.integrations.gemini.schemas import GeminiStatus

    engine = SafetyEngine()
    test_drugs = ["Warfarin", "Amiodarone"]
    p4_response = engine.analyze_medications(test_drugs)

    if not p4_response.findings:
        print("ERROR: Phase 4 returned 0 findings for Warfarin + Amiodarone.")
        sys.exit(1)

    p4_finding = p4_response.findings[0]
    p4_original_decision = p4_finding.decision.value
    p4_pair_id = p4_finding.pair_id

    print(f"Phase 4 Deterministic Engine Result: {p4_original_decision}")
    print(f"Phase 4 Pair ID:                     {p4_pair_id}")
    print("-" * 70)

    # 2. Execute ONE controlled real Gemini API call
    client = GeminiClient(api_key=api_key, model=gemini_model, timeout=timeout_sec, max_retries=max_retries)
    service = GeminiService(client=client)

    print("Executing single real Gemini API request...")
    t0 = time.perf_counter()
    regimen_assessment = service.analyze_regimen(
        pair_findings=p4_response.findings,
        canonical_medications=["amiodarone", "warfarin"]
    )
    total_latency_ms = round((time.perf_counter() - t0) * 1000, 2)

    telemetry = regimen_assessment.telemetry
    pair_assessments = regimen_assessment.pair_assessments

    if p4_pair_id in pair_assessments:
        pair_assess = pair_assessments[p4_pair_id]
    elif len(pair_assessments) > 0:
        pair_assess = list(pair_assessments.values())[0]
    else:
        pair_assess = None

    # 3. Secret Isolation Verification
    leak_detected = False
    all_str_output = (
        str(regimen_assessment.regimen_summary) +
        str(telemetry.raw_error_message or "") +
        (str(pair_assess.reasoning_summary) if pair_assess else "") +
        (str(pair_assess.pharmacological_mechanism) if pair_assess else "")
    )
    if api_key in all_str_output:
        leak_detected = True

    # 4. Invariant Check: Phase 4 was NOT modified
    phase4_unchanged = (p4_finding.decision.value == p4_original_decision)

    # 5. Compile and Print Comprehensive Phase D Report
    request_succeeded = (telemetry.status == GeminiStatus.LIVE)
    assessment_source = pair_assess.assessment_source if pair_assess else "PHASE4_FALLBACK"
    gemini_assessment_display = pair_assess.assessment if (pair_assess and pair_assess.assessment_source == "GEMINI") else "null (unavailable)"
    gemini_agreement_display = str(pair_assess.gemini_agreement) if (pair_assess and pair_assess.assessment_source == "GEMINI") else "null (unavailable)"

    print("\n" + "=" * 70)
    print("PHASE D LIVE GEMINI API SMOKE TEST REPORT")
    print("=" * 70)
    print(f"1. Gemini API Request:           {'SUCCEEDED' if request_succeeded else 'FAILED'}")
    print(f"2. Gemini Model Used:            {telemetry.model_used}")
    print(f"3. Gemini Status:                {telemetry.status.value}")
    print(f"4. HTTP Status Code:             {telemetry.http_status or 'N/A'}")
    print(f"5. Structured Response Valid:    {'YES (Pydantic validated)' if (pair_assess is not None) else 'NO'}")
    print(f"6. Gemini Assessment:            {gemini_assessment_display}")
    print(f"7. Existing Phase 4 Result:      {p4_original_decision}")
    print(f"8. Gemini / Phase 4 Agreement:   {gemini_agreement_display}")
    print(f"9. Assessment Source:            {assessment_source}")
    print(f"10. Latency (API Operation):     {telemetry.latency_ms:.2f} ms")
    print(f"    Total Roundtrip Duration:    {total_latency_ms:.2f} ms")
    print(f"11. API Errors / Quota Issues:   {telemetry.raw_error_message or 'None'}")
    print(f"12. API Key Secret Isolation:    {'VERIFIED (Zero Leakage)' if not leak_detected else 'FAIL: LEAK DETECTED'}")
    print(f"13. Phase 4 Result Preserved:    {'YES (Not overwritten)' if phase4_unchanged else 'FAIL: OVERWRITTEN'}")

    if pair_assess:
        print("\nClinical Rationale / Status:")
        print(f" - Reasoning Summary:            {pair_assess.reasoning_summary}")
        if pair_assess.assessment_source == "GEMINI":
            conf_val = pair_assess.confidence_rating.value if hasattr(pair_assess.confidence_rating, "value") else pair_assess.confidence_rating
            print(f" - Subjective Confidence Rating: {conf_val}")
            print(f" - Pharmacological Mechanism:    {pair_assess.pharmacological_mechanism}")
        print(f" - Requires Professional Review: {pair_assess.requires_professional_review}")

    print("=" * 70)

    # Save artifact report (with zero secrets)
    report_dict = {
        "timestamp": telemetry.timestamp,
        "model_used": telemetry.model_used,
        "gemini_status": telemetry.status.value,
        "http_status": telemetry.http_status,
        "latency_ms": telemetry.latency_ms,
        "total_latency_ms": total_latency_ms,
        "request_succeeded": request_succeeded,
        "assessment_source": assessment_source,
        "phase4_result": p4_original_decision,
        "gemini_result": pair_assess.assessment if (pair_assess and pair_assess.assessment_source == "GEMINI") else None,
        "gemini_agreement": pair_assess.gemini_agreement if (pair_assess and pair_assess.assessment_source == "GEMINI") else None,
        "confidence_rating": (pair_assess.confidence_rating.value if hasattr(pair_assess.confidence_rating, 'value') else pair_assess.confidence_rating) if (pair_assess and pair_assess.confidence_rating) else None,
        "pharmacological_mechanism": pair_assess.pharmacological_mechanism if pair_assess else None,
        "reasoning_summary": pair_assess.reasoning_summary if pair_assess else None,
        "secret_isolated": not leak_detected,
        "phase4_preserved": phase4_unchanged,
        "raw_error": telemetry.raw_error_message
    }

    reports_dir = PROJECT_ROOT / "reports"
    reports_dir.mkdir(exist_ok=True)
    report_path = reports_dir / "phase_d_smoke_test_result.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report_dict, f, indent=2)

    print(f"Report written to: {report_path}")
    print("=" * 70)

    if not request_succeeded:
        sys.exit(2)


if __name__ == "__main__":
    run_smoke_test()
