/**
 * MediSafe AI — Frontend Type Definitions
 * File: frontend/src/types/api.ts
 *
 * Authoritative TypeScript data contracts synchronized with FastAPI backend.
 * DO NOT invent or alter clinical schema fields.
 */

export type DecisionStatus =
  | "CRITICAL"
  | "ADVISORY"
  | "REVIEW"
  | "NO_DOCUMENTED_INTERACTION"
  | "REVIEW_REQUIRED";

export type EvidenceStatus =
  | "KNOWN_DOCUMENTED_INTERACTION"
  | "NO_DOCUMENTED_INTERACTION_FOUND"
  | "INSUFFICIENT_EVIDENCE_UNRESOLVED";

export type ConfidenceLevel =
  | "HIGH_CONFIDENCE"
  | "MODERATE_CONFIDENCE"
  | "LOW_CONFIDENCE_REVIEW";

export type DuplicateType =
  | "EXACT_DUPLICATE"
  | "SAME_ACTIVE_INGREDIENT"
  | "SAME_THERAPEUTIC_CLASS";

export type ReviewItemStatus =
  | "UNRESOLVED"
  | "AMBIGUOUS"
  | "INVALID"
  | "CONFLICT"
  | "ERROR";

export type UserRole = "ADMIN" | "CLINICIAN" | "REVIEWER";

export interface UserProfile {
  id: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export interface HealthResponse {
  status: string;
  service: string;
  phase4: string;
  phase5: string;
}

export interface AnalyzeManualRequest {
  input_type: "manual";
  medications: string[];
  patient_context?: Record<string, any>;
}

export interface ReviewItem {
  candidate_id?: string;
  raw_text: string;
  status: ReviewItemStatus;
  reason: string;
  candidates: string[];
  source_page?: number;
}

export interface ReviewActionResponse {
  id: string;
  reviewer_email: string;
  action: "CONFIRMED" | "DISMISSED" | "NEEDS_MORE_INFORMATION";
  notes?: string;
  created_at: string;
}

export interface ReviewItemDetail {
  id: string;
  analysis_id: string;
  candidate_id?: string;
  raw_text: string;
  status: string;
  reason: string;
  candidates: string[];
  source_page?: number;
  review_status: "PENDING_REVIEW" | "IN_REVIEW" | "REVIEWED";
  created_at: string;
  updated_at: string;
  actions: ReviewActionResponse[];
}

export interface MedicationOccurrence {
  raw_text: string;
  candidate_drug?: string;
  strength?: string;
  frequency?: string;
  source_page?: number;
  ocr_confidence?: number;
  resolution_confidence?: number;
}

export interface ResolvedMedication {
  canonical_name: string;
  display_name?: string;
  pubchem_cid?: string;
  atc_codes: string[];
  occurrence_count: number;
  strengths: string[];
  frequencies: string[];
  has_conflict: boolean;
  requires_review: boolean;
  review_reasons: string[];
  occurrences: MedicationOccurrence[];
}

export interface LiveEvidenceItem {
  source: string;
  evidence_type: string;
  title: string;
  summary: string;
  source_identifier?: string;
  source_url?: string;
  retrieved_at: string;
  stale: boolean;
}

export interface LivePairEvidence {
  pair_id: string;
  drug_a?: string;
  drug_b?: string;
  pair_evidence_status: string;
  direct_evidence_found: boolean;
  local_ddi_present: boolean;
  local_ddi_outcomes: string[];
  fda_evidence_items: LiveEvidenceItem[];
  reconciliation_summary: string;
  limitations: string[];
}

export interface LiveIdentity {
  provider: string;
  status: string;
  normalized_name?: string;
  rxcui?: string;
  ingredient_names: string[];
  tty?: string;
  retrieved_at: string;
  stale: boolean;
}

export interface LiveEvidenceRegimen {
  identities: Record<string, LiveIdentity>;
  pairs: Record<string, LivePairEvidence>;
  availability: Record<string, string>;
  regimen_limitations: string[];
  disclaimer: string;
}

export interface GeminiTelemetry {
  status: "LIVE" | "RATE_LIMITED" | "QUOTA_EXCEEDED" | "AUTH_FAILURE" | "TIMEOUT" | "API_UNAVAILABLE" | "DISABLED";
  model_used: string;
  latency_ms: number;
  timestamp: string;
  error_category?: string;
  http_status?: number;
  raw_error_message?: string;
}

export interface GeminiPairAssessment {
  pair_id: string;
  drug_a: string;
  drug_b: string;
  assessment: DecisionStatus | null;
  existing_engine_result: DecisionStatus;
  gemini_agreement: boolean | null;
  assessment_source: "GEMINI" | "PHASE4_FALLBACK";
  confidence_rating?: "HIGH" | "MODERATE" | "LOW" | null;
  reasoning_summary: string;
  evidence_used: string[];
  uncertainty: string;
  pharmacological_mechanism?: string;
  inconsistencies_detected: string[];
  evidence_gaps_identified: string[];
  requires_professional_review: boolean;
}

export interface GeminiRegimenAssessment {
  telemetry: GeminiTelemetry;
  overall_consensus: string | null;
  regimen_agreement: boolean | null;
  assessment_source: "GEMINI" | "PHASE4_FALLBACK";
  pair_assessments: Record<string, GeminiPairAssessment>;
  regimen_summary: string;
  limitations: string[];
  disclaimer: string;
}

export interface PairFinding {
  pair_id: string;
  drug_a_raw: string;
  drug_b_raw: string;
  drug_a_canonical: string;
  drug_b_canonical: string;
  decision: DecisionStatus;
  confidence: ConfidenceLevel;
  evidence_status: EvidenceStatus;
  model_probability?: number;
  requires_professional_review: boolean;
  explanation_summary: string;
  clinical_evidence: string[];
  why_flagged: string[];
  uncertainty_notes: string[];
  live_evidence?: LivePairEvidence;
  gemini?: GeminiPairAssessment;
}

export interface DuplicateFinding {
  duplicate_type: DuplicateType;
  drug_a: string;
  drug_b: string;
  atc_code?: string;
  clinical_description: string;
  review_recommendation: string;
}

export interface AuditRecord {
  audit_id: string;
  timestamp_utc: string;
  engine_version: string;
  input_medications: string[];
  normalized_medications: string[];
  pair_count: number;
  critical_count: number;
  advisory_count: number;
  review_count: number;
  no_documented_interaction_count: number;
  duplicate_count: number;
  overall_status: DecisionStatus;
  requires_professional_review: boolean;
}

export interface ProcessingMetadata {
  request_id: string;
  input_type: string;
  pipeline_processing_time_ms: number;
  phase4_processing_time_ms?: number;
  total_time_ms: number;
  pages_processed: number;
}

export interface AnalyzeResponse {
  request_id: string;
  status: "READY_FOR_SAFETY_ANALYSIS" | "REVIEW_REQUIRED" | "EMPTY";
  phase4_called: boolean;
  overall_status?: DecisionStatus;
  reason?: string;
  medications_input: string[];
  canonical_medications: string[];
  resolved_medications: ResolvedMedication[];
  review_items: ReviewItem[];
  detected_issues: string[];
  pair_findings: PairFinding[];
  duplicate_findings: DuplicateFinding[];
  audit_record?: AuditRecord;
  audit_identifier?: string;
  live_evidence?: LiveEvidenceRegimen;
  gemini_regimen?: GeminiRegimenAssessment;
  disclaimer: string;
  processing_metadata: ProcessingMetadata;
}

export interface AnalysisSummaryItem {
  id: string;
  created_at: string;
  input_type: string;
  status: string;
  overall_status?: DecisionStatus;
  phase4_called: boolean;
  medication_count: number;
  findings_count: number;
  review_items_count: number;
  total_time_ms: number;
}

export interface AnalysisListResponse {
  total: number;
  items: AnalysisSummaryItem[];
}

export interface ErrorResponse {
  request_id: string;
  error_type: string;
  message: string;
  details?: any;
}

/** Local session history item */
export interface SessionHistoryItem {
  id: string;
  timestamp: string;
  inputType: "manual" | "document";
  medicationCount: number;
  overallStatus: DecisionStatus;
  findingsCount: number;
  auditId?: string;
  response: AnalyzeResponse;
}
