"""
MediSafe AI — Phase 11 Real Internet Smoke Test (Optional)
Script: src/phase11/smoke_test_live_apis.py

Tests real-world live outbound HTTP connectivity to:
1. NLM RxNorm REST API (https://rxnav.nlm.nih.gov/REST)
2. FDA openFDA Drug Labeling API (https://api.fda.gov/drug/label.json)

Records latency, HTTP status, and payload completeness.
DO NOT run as part of automated CI/CD without network access.
"""

import time
import json
from typing import Dict, Any

from src.integrations.rxnorm.client import RxNormClient
from src.integrations.openfda.client import OpenFDAClient


def run_live_api_smoke_test() -> Dict[str, Any]:
    results = {
        "timestamp": time.time(),
        "rxnorm": {},
        "openfda": {},
        "overall_status": "UNKNOWN"
    }

    # 1. NLM RxNorm Smoke Test
    print("Testing NLM RxNorm API...")
    rx_client = RxNormClient(timeout=5.0)
    t0 = time.perf_counter()
    try:
        rxcui = rx_client.find_rxcui_by_name("warfarin")
        t_rx = round((time.perf_counter() - t0) * 1000, 2)
        if rxcui:
            props = rx_client.get_rxcui_properties(rxcui)
            results["rxnorm"] = {
                "status": "SUCCESS",
                "rxcui": rxcui,
                "concept_name": props.get("name"),
                "tty": props.get("tty"),
                "latency_ms": t_rx
            }
            print(f"✓ RxNorm OK: Warfarin -> RxCUI {rxcui} in {t_rx}ms")
        else:
            results["rxnorm"] = {
                "status": "NOT_FOUND",
                "latency_ms": t_rx
            }
            print(f"- RxNorm returned no ID for warfarin in {t_rx}ms")
    except Exception as e:
        t_rx = round((time.perf_counter() - t0) * 1000, 2)
        results["rxnorm"] = {
            "status": "FAILED",
            "error": str(e),
            "latency_ms": t_rx
        }
        print(f"✗ RxNorm FAILED in {t_rx}ms: {e}")

    # 2. FDA openFDA Smoke Test
    print("\nTesting FDA openFDA API...")
    fda_client = OpenFDAClient(timeout=5.0)
    t1 = time.perf_counter()
    try:
        label = fda_client.get_label_by_name("warfarin")
        t_fda = round((time.perf_counter() - t1) * 1000, 2)
        if label:
            interactions = label.get("drug_interactions", [])
            results["openfda"] = {
                "status": "SUCCESS",
                "generic_name": label.get("openfda", {}).get("generic_name", [""])[0],
                "interactions_count": len(interactions),
                "latency_ms": t_fda
            }
            print(f"✓ openFDA OK: Label retrieved with {len(interactions)} interaction section(s) in {t_fda}ms")
        else:
            results["openfda"] = {
                "status": "NOT_FOUND",
                "latency_ms": t_fda
            }
            print(f"- openFDA returned no label for warfarin in {t_fda}ms")
    except Exception as e:
        t_fda = round((time.perf_counter() - t1) * 1000, 2)
        results["openfda"] = {
            "status": "FAILED",
            "error": str(e),
            "latency_ms": t_fda
        }
        print(f"✗ openFDA FAILED in {t_fda}ms: {e}")

    rx_ok = results["rxnorm"].get("status") == "SUCCESS"
    fda_ok = results["openfda"].get("status") == "SUCCESS"
    results["overall_status"] = "ALL_PASSED" if (rx_ok and fda_ok) else "PARTIAL_OR_FAILED"

    return results


if __name__ == "__main__":
    res = run_live_api_smoke_test()
    print("\nSmoke Test Summary:")
    print(json.dumps(res, indent=2))
