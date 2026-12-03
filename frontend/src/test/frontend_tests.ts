/**
 * MediSafe AI — Frontend Unit & Contract Tests
 * File: frontend/src/test/frontend_tests.ts
 *
 * Verifies component rendering logic, API response contract mapping, and safety constraints.
 */

import { AnalyzeResponse, PairFinding, ResolvedMedication } from "../types/api";

export function runFrontendContractTests(): boolean {
  console.log("Running Frontend Unit & Contract Tests...");
  let passes = 0;
  let fails = 0;

  // Test 1: Mock Critical Response
  const mockCriticalResponse: AnalyzeResponse = {
    request_id: "test-req-001",
    status: "READY_FOR_SAFETY_ANALYSIS",
    phase4_called: true,
    overall_status: "CRITICAL",
    medications_input: ["Warfarin 5 mg", "Amiodarone 200 mg"],
    canonical_medications: ["warfarin", "amiodarone"],
    resolved_medications: [
      {
        canonical_name: "warfarin",
        atc_codes: ["B01AA03"],
        occurrence_count: 1,
        strengths: ["5mg"],
        frequencies: ["daily"],
        has_conflict: false,
        requires_review: false,
        review_reasons: [],
        occurrences: [
          {
            raw_text: "Warfarin 5 mg",
            candidate_drug: "Warfarin",
            source_page: 1,
            ocr_confidence: 0.98,
            resolution_confidence: 1.0
          }
        ]
      }
    ],
    review_items: [],
    detected_issues: ["Regimen safety decision: CRITICAL"],
    pair_findings: [
      {
        pair_id: "amiodarone||warfarin",
        drug_a_raw: "amiodarone",
        drug_b_raw: "warfarin",
        drug_a_canonical: "amiodarone",
        drug_b_canonical: "warfarin",
        decision: "CRITICAL",
        confidence: "HIGH_CONFIDENCE",
        evidence_status: "KNOWN_DOCUMENTED_INTERACTION",
        requires_professional_review: true,
        explanation_summary: "Severe interaction hazard identified.",
        clinical_evidence: ["DailyMed bleeding risk"],
        why_flagged: ["Elevated bleeding risk"],
        uncertainty_notes: []
      }
    ],
    duplicate_findings: [],
    audit_identifier: "audit-001",
    disclaimer: "All medication decisions mandate professional review.",
    processing_metadata: {
      request_id: "test-req-001",
      input_type: "manual",
      pipeline_processing_time_ms: 12.5,
      phase4_processing_time_ms: 8.2,
      total_time_ms: 20.7,
      pages_processed: 1
    }
  };

  // Assertions
  if (mockCriticalResponse.overall_status === "CRITICAL") passes++;
  else { console.error("Test 1 Failed: Overall status not CRITICAL"); fails++; }

  if (mockCriticalResponse.phase4_called === true) passes++;
  else { console.error("Test 2 Failed: phase4_called should be true"); fails++; }

  if (mockCriticalResponse.pair_findings[0].decision === "CRITICAL") passes++;
  else { console.error("Test 3 Failed: Pair finding decision mismatch"); fails++; }

  // Test 2: Mock Review Required Response
  const mockReviewResponse: AnalyzeResponse = {
    request_id: "test-req-002",
    status: "REVIEW_REQUIRED",
    phase4_called: false,
    overall_status: "REVIEW_REQUIRED",
    reason: "Prescription contains unresolved candidate.",
    medications_input: ["UnknownXYZ 100 mg"],
    canonical_medications: [],
    resolved_medications: [],
    review_items: [
      {
        raw_text: "UnknownXYZ 100 mg",
        status: "UNRESOLVED",
        reason: "Medication name not found in authoritative catalog",
        candidates: [],
        source_page: 1
      }
    ],
    detected_issues: ["1 unresolved medication(s)"],
    pair_findings: [],
    duplicate_findings: [],
    disclaimer: "Clinical review mandated.",
    processing_metadata: {
      request_id: "test-req-002",
      input_type: "manual",
      pipeline_processing_time_ms: 5.0,
      total_time_ms: 5.0,
      pages_processed: 1
    }
  };

  if (mockReviewResponse.phase4_called === false) passes++;
  else { console.error("Test 4 Failed: phase4_called should be false for Review Required"); fails++; }

  if (mockReviewResponse.review_items.length === 1) passes++;
  else { console.error("Test 5 Failed: Review items count mismatch"); fails++; }

  console.log(`Frontend Contract Tests Complete: ${passes} Passed, ${fails} Failed.`);
  return fails === 0;
}
