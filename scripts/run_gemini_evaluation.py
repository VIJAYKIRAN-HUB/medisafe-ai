"""
MediSafe AI — Controlled Gemini Evaluation & Disagreement Analysis Runner
Script: scripts/run_gemini_evaluation.py

Methodological Rigor & Regulatory Constraints:
1. Zero API key leakage.
2. Controlled evaluation against fixed benchmark (DailyMed Ground Truth Positive + Sampled-Unobserved).
3. Explicit Disagreement Analysis: Categorizes escalations, de-escalations, and evidence variances.
4. Frozen Phase 4 SafetyEngine integrity maintained 100%.
5. No claims of standalone clinical accuracy.
"""

import sys
import os
import time
import json
import argparse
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


def run_evaluation():
    parser = argparse.ArgumentParser(description="MediSafe AI Controlled Gemini Evaluation Runner")
    parser.add_argument(
        "--samples-per-class",
        type=int,
        default=5,
        help="Number of pairs to evaluate per class (5 positive + 5 unobserved = 10 total by default)"
    )
    parser.add_argument(
        "--pace",
        type=float,
        default=1.0,
        help="Delay in seconds between outbound Gemini API calls to prevent 429 rate-limiting"
    )
    args = parser.parse_args()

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

    total_pairs = args.samples_per_class * 2
    print("=" * 75)
    print("MEDISAFE AI — CONTROLLED GEMINI EVALUATION & DISAGREEMENT AUDIT")
    print("=" * 75)
    print(f"Target Model:            {gemini_model}")
    print(f"Configured Timeout:      {timeout_sec}s")
    print(f"Configured Retry Limit:  {max_retries}")
    print(f"Request Pacing:          {args.pace}s interval between calls")
    print(f"Benchmark Sample Size:   {total_pairs} pairs ({args.samples_per_class} Positive + {args.samples_per_class} Sampled-Unobserved)")
    print("-" * 75)

    from src.integrations.gemini.service import GeminiService
    from src.integrations.gemini.client import GeminiClient
    from src.integrations.gemini.evaluator import GeminiEvaluator

    client = GeminiClient(api_key=api_key, model=gemini_model, timeout=timeout_sec, max_retries=max_retries)
    service = GeminiService(client=client)
    evaluator = GeminiEvaluator(gemini_service=service)

    print("Beginning controlled evaluation benchmark...")
    t_start = time.perf_counter()
    metrics = evaluator.evaluate_benchmark(
        max_samples_per_class=args.samples_per_class,
        pace_seconds=args.pace
    )
    total_eval_duration = round(time.perf_counter() - t_start, 2)

    # Secret Isolation Check
    leak_detected = False
    all_str = str(metrics.model_dump())
    if api_key in all_str:
        leak_detected = True

    print("\n" + "=" * 75)
    print("EVALUATION & DISAGREEMENT SUMMARY")
    print("=" * 75)
    print(f"Total Pairs Evaluated:           {metrics.total_samples}")
    print(f"Total Evaluation Duration:       {total_eval_duration:.2f} s")
    print(f"Latency P50:                     {metrics.latency_p50_ms:.2f} ms")
    print(f"Latency P95:                     {metrics.latency_p95_ms:.2f} ms")
    print(f"API Failures / Timeouts:         {metrics.gemini_api_failures}")
    print(f"API Secret Isolation:            {'VERIFIED (Zero Leakage)' if not leak_detected else 'FAIL: LEAK DETECTED'}")
    print("-" * 75)
    print(f"Phase 4 Deterministic Recall:    {metrics.phase4_recall * 100:.1f}% (FN = {metrics.phase4_false_negatives})")
    print(f"Gemini Agreement Rate:           {metrics.gemini_agreement_with_phase4 * 100:.1f}% ({metrics.concordant_count}/{metrics.total_samples} pairs concordant)")
    print(f"Concordant Pairs:                {metrics.concordant_count}")
    print(f"Gemini Escalations (Adv -> Crit):{metrics.escalations_count}")
    print(f"Gemini De-escalations:           {metrics.deescalations_count}")
    print(f"Unobserved Flagged as Interacting:{metrics.unobserved_flagged_count}")
    print(f"Documented Missed by Gemini:     {metrics.documented_missed_count}")
    print("=" * 75)

    if metrics.disagreement_cases:
        print("\nDISAGREEMENT AUDIT LOG:")
        print(f"{'Pair ID':<30} | {'Phase 4':<10} | {'Gemini':<10} | {'Category':<20}")
        print("-" * 75)
        for case in metrics.disagreement_cases:
            gem_val = case.gemini_assessment or "NULL"
            print(f"{case.pair_id:<30} | {case.phase4_decision:<10} | {gem_val:<10} | {case.disagreement_category:<20}")
            if case.pharmacological_mechanism:
                print(f"  └─ Mechanism: {case.pharmacological_mechanism}")
            print(f"  └─ Implication: {case.clinical_implication}")

    # Generate and save reports
    reports_dir = PROJECT_ROOT / "reports"
    reports_dir.mkdir(exist_ok=True)

    json_path = reports_dir / "gemini_evaluation_results.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(metrics.model_dump(), f, indent=2)

    md_report = evaluator.generate_markdown_report(metrics)
    md_path = reports_dir / "gemini_disagreement_analysis.md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_report)

    print("\n" + "=" * 75)
    print(f"Structured metrics JSON written to: {json_path}")
    print(f"Clinical analysis Markdown report written to: {md_path}")
    print("=" * 75)


if __name__ == "__main__":
    run_evaluation()
