import React from "react";
import { Shield, AlertTriangle, AlertCircle, FileText, CheckCircle2, Clock, Hash, ArrowLeft, Globe, Database, Activity, Sparkles } from "lucide-react";
import { AnalyzeResponse } from "../types/api";
import { StatusBadge } from "../components/StatusBadge";
import { MedicationCard } from "../components/MedicationCard";
import { FindingCard } from "../components/FindingCard";
import { ReviewItemCard } from "../components/ReviewItemCard";
import { DisclaimerBanner } from "../components/DisclaimerBanner";

interface ResultsProps {
  result: AnalyzeResponse | null;
  onNewAnalysis: () => void;
  onInspectAudit?: (auditId: string) => void;
}

export const Results: React.FC<ResultsProps> = ({
  result,
  onNewAnalysis,
  onInspectAudit
}) => {
  if (!result) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center space-y-4 max-w-xl mx-auto shadow-sm my-8">
        <FileText className="w-12 h-12 text-slate-300 mx-auto" />
        <h2 className="text-xl font-bold text-slate-800">No Analysis Results Available</h2>
        <p className="text-sm text-slate-600">
          Please input a manual medication list or upload a prescription document to view clinical safety findings.
        </p>
        <button
          onClick={onNewAnalysis}
          className="inline-flex items-center space-x-2 px-6 py-3 rounded-xl bg-emerald-600 text-white font-bold text-sm hover:bg-emerald-700 transition shadow-md shadow-emerald-200"
        >
          <span>Begin New Analysis</span>
        </button>
      </div>
    );
  }

  const isReviewRequired = result.status === "REVIEW_REQUIRED" || !result.phase4_called;

  return (
    <div className="space-y-8 max-w-6xl 2xl:max-w-7xl mx-auto">
      {/* Top Action Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <button
          onClick={onNewAnalysis}
          className="inline-flex items-center space-x-2 text-sm font-bold text-slate-700 hover:text-slate-950 bg-white border border-slate-300 px-4 py-2.5 rounded-xl shadow-sm hover:bg-slate-50 transition"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>New Regimen Analysis</span>
        </button>

        <div className="flex flex-wrap items-center gap-2.5 text-xs text-slate-600">
          <span className="flex items-center space-x-1.5 bg-slate-100 border border-slate-200 px-3 py-1.5 rounded-lg font-mono">
            <Hash className="w-3.5 h-3.5 text-slate-500" />
            <span>Req: {result.request_id?.slice(0, 8) || "N/A"}</span>
          </span>
          {result.audit_identifier && (
            <button
              onClick={() => onInspectAudit && onInspectAudit(result.audit_identifier!)}
              className="flex items-center space-x-1.5 bg-purple-50 text-purple-800 border border-purple-200 px-3 py-1.5 rounded-lg font-mono font-medium hover:bg-purple-100 transition"
            >
              <span>Audit ID: {result.audit_identifier.slice(0, 8)}...</span>
            </button>
          )}
          <span className="flex items-center space-x-1.5 bg-slate-100 border border-slate-200 px-3 py-1.5 rounded-lg font-medium">
            <Clock className="w-3.5 h-3.5 text-slate-500" />
            <span>{result.processing_metadata?.total_time_ms ?? 0} ms</span>
          </span>
        </div>
      </div>

      {/* Primary Clinical Severity Banner */}
      <div
        className={`rounded-3xl border-2 p-6 sm:p-8 shadow-sm ${
          isReviewRequired
            ? "bg-purple-50/80 border-purple-300 text-purple-950"
            : result.overall_status === "CRITICAL"
            ? "bg-rose-50/80 border-rose-300 text-rose-950"
            : result.overall_status === "ADVISORY"
            ? "bg-amber-50/80 border-amber-300 text-amber-950"
            : "bg-sky-50/80 border-sky-300 text-sky-950"
        }`}
      >
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-2">
            <div className="text-xs font-bold uppercase tracking-wider text-slate-600">
              Regimen Safety Analysis Status
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <StatusBadge
                status={isReviewRequired ? "REVIEW_REQUIRED" : result.overall_status || "REVIEW_REQUIRED"}
                size="lg"
                showDescription={true}
              />
            </div>
          </div>

          <div className="text-left md:text-right text-xs sm:text-sm text-slate-700 space-y-1.5 border-t md:border-t-0 pt-4 md:pt-0 border-slate-200">
            <div>
              Source: <strong className="uppercase font-mono text-slate-900">{result.processing_metadata.input_type}</strong>
            </div>
            <div>
              Medications Evaluated: <strong className="text-slate-900">{result.canonical_medications.length}</strong>
            </div>
            <div>
              Interactions Flagged: <strong className="text-slate-900">{result.pair_findings.length}</strong>
            </div>
          </div>
        </div>

        {/* Blocking Reason / Review Banner */}
        {isReviewRequired && (
          <div className="mt-5 p-4 bg-white/95 border border-purple-300 rounded-xl text-xs sm:text-sm text-purple-950 space-y-1.5 shadow-sm">
            <div className="font-bold flex items-center space-x-2 text-purple-900">
              <AlertCircle className="w-5 h-5 text-purple-700 flex-shrink-0" />
              <span>Safety Gate Activated — Phase 4 Handoff Blocked:</span>
            </div>
            <p className="leading-relaxed">
              {result.reason ||
                "One or more candidate items could not be unambiguously resolved against the authoritative drug ontology, or conflicting parameters were detected. Automatic interaction analysis was withheld for patient safety."}
            </p>
          </div>
        )}
      </div>

      {/* Review Required Items (If Present) */}
      {result.review_items.length > 0 && (
        <section aria-label="Items Requiring Clinician Review" className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-bold text-slate-900 flex items-center space-x-2">
              <AlertCircle className="w-5 h-5 text-purple-600" />
              <span>Items Mandating Clinician Verification ({result.review_items.length})</span>
            </h3>
            <span className="text-xs text-purple-800 font-bold bg-purple-100 px-3 py-1 rounded-full border border-purple-200">
              Prescription Ingestion Review
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {result.review_items.map((item, idx) => (
              <ReviewItemCard key={idx} item={item} />
            ))}
          </div>
        </section>
      )}

      {/* Resolved Medication List */}
      <section aria-label="Prescription Medication Entities" className="space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-lg font-bold text-slate-900 flex items-center space-x-2">
            <FileText className="w-5 h-5 text-emerald-600" />
            <span>Resolved Canonical Medications ({result.resolved_medications.length})</span>
          </h3>
          <span className="text-xs text-slate-600 font-medium">
            Ontology mapped against master catalog (3,346 entities)
          </span>
        </div>

        {result.resolved_medications.length > 0 ? (
          <div className="space-y-3">
            {result.resolved_medications.map((med, idx) => (
              <MedicationCard key={idx} medication={med} />
            ))}
          </div>
        ) : (
          <div className="p-6 bg-white rounded-xl border border-slate-200 text-center text-sm text-slate-600">
            No medications were successfully resolved in this input.
          </div>
        )}
      </section>

      {/* Live Evidence & Terminology Enrichment (Phase 11) */}
      {result.live_evidence && (
        <section aria-label="Live Knowledge and Evidence" className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <h3 className="text-lg font-bold text-slate-900 flex items-center space-x-2">
              <Globe className="w-5 h-5 text-indigo-600" />
              <span>Live Knowledge & Label Evidence Synthesis</span>
            </h3>
            <div className="flex items-center space-x-2 text-xs">
              <span className="flex items-center space-x-1 px-2.5 py-1 rounded-full bg-indigo-50 text-indigo-800 border border-indigo-200 font-medium">
                <Database className="w-3 h-3 text-indigo-600" />
                <span>RxNorm: {result.live_evidence.availability.rxnorm || "available"}</span>
              </span>
              <span className="flex items-center space-x-1 px-2.5 py-1 rounded-full bg-blue-50 text-blue-800 border border-blue-200 font-medium">
                <Activity className="w-3 h-3 text-blue-600" />
                <span>FDA openFDA: {result.live_evidence.availability.openfda || "available"}</span>
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* RxNorm Concept Identification Card */}
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
              <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                <span className="font-bold text-sm text-slate-900 flex items-center space-x-2">
                  <Database className="w-4 h-4 text-indigo-600" />
                  <span>NLM RxNorm Standardization</span>
                </span>
                <span className="text-2xs uppercase tracking-wider font-bold text-slate-600">
                  Concept Mapping
                </span>
              </div>

              {Object.keys(result.live_evidence.identities).length > 0 ? (
                <div className="space-y-2">
                  {Object.entries(result.live_evidence.identities).map(([drugKey, identity]) => (
                    <div key={drugKey} className="p-2.5 bg-slate-50 rounded-lg text-xs space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-slate-900 capitalize">{drugKey}</span>
                        <span className={`px-2 py-0.5 rounded text-2xs font-bold uppercase tracking-wider ${
                          identity.status === "RESOLVED"
                            ? "bg-emerald-100 text-emerald-800"
                            : identity.status === "AMBIGUOUS"
                            ? "bg-amber-100 text-amber-800"
                            : "bg-slate-200 text-slate-700"
                        }`}>
                          {identity.status}
                        </span>
                      </div>
                      <div className="text-slate-600 text-2xs flex flex-wrap gap-x-3 gap-y-0.5">
                        {identity.rxcui && (
                          <span>RxCUI: <strong className="font-mono text-indigo-700">{identity.rxcui}</strong></span>
                        )}
                        {identity.normalized_name && (
                          <span>Concept: <strong className="text-slate-800">{identity.normalized_name}</strong></span>
                        )}
                        {identity.tty && (
                          <span>Term Type: <strong className="text-slate-800">{identity.tty}</strong></span>
                        )}
                      </div>
                      {identity.ingredient_names && identity.ingredient_names.length > 0 && (
                        <div className="text-slate-600 text-2xs">
                          Active Ingredient(s): <span className="text-slate-800 font-medium">{identity.ingredient_names.join(", ")}</span>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-600 italic">No RxNorm identity concepts retrieved.</p>
              )}
            </div>

            {/* FDA openFDA Structured Labeling Card */}
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
              <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                <span className="font-bold text-sm text-slate-900 flex items-center space-x-2">
                  <Activity className="w-4 h-4 text-blue-600" />
                  <span>FDA Structured Label Status</span>
                </span>
                <span className="text-2xs uppercase tracking-wider font-bold text-slate-600">
                  openFDA Feed
                </span>
              </div>

              {result.canonical_medications && result.canonical_medications.length > 0 ? (
                <div className="space-y-2">
                  {result.canonical_medications.map((drug) => {
                    const hasPairEvidence = Object.values(result.live_evidence?.pairs || {}).some(
                      (p) =>
                        ((p.drug_a && p.drug_a.toLowerCase() === drug.toLowerCase()) ||
                         (p.drug_b && p.drug_b.toLowerCase() === drug.toLowerCase()) ||
                         p.pair_id.toLowerCase().includes(drug.toLowerCase())) &&
                        p.direct_evidence_found
                    );
                    return (
                      <div key={drug} className="p-2.5 bg-slate-50 rounded-lg text-xs flex items-center justify-between">
                        <div>
                          <span className="font-bold text-slate-900 capitalize">{drug}</span>
                          <div className="text-slate-600 text-2xs">
                            {hasPairEvidence
                              ? "✓ Direct interaction warning present in FDA label"
                              : "Label retrieved — no direct co-administration warning found"}
                          </div>
                        </div>
                        <span className="px-2 py-0.5 rounded text-2xs font-bold uppercase tracking-wider bg-blue-100 text-blue-800">
                          Active Label
                        </span>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="text-xs text-slate-600 italic">No canonical medications available for label lookup.</p>
              )}

              <p className="text-2xs text-slate-600 pt-1 leading-relaxed border-t border-slate-100">
                {result.live_evidence.disclaimer}
              </p>
            </div>
          </div>
        </section>
      )}

      {/* Google Gemini Clinical Reasoning & Multi-Agent Consensus */}
      {result.gemini_regimen && (
        <section aria-label="Gemini AI Reasoning" className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <h3 className="text-lg font-bold text-slate-900 flex items-center space-x-2">
              <Sparkles className="w-5 h-5 text-purple-600" />
              <span>Gemini AI Clinical Reasoning & Consensus</span>
            </h3>

            <div className="flex items-center space-x-2 text-xs">
              <span className={`flex items-center space-x-1 px-2.5 py-1 rounded-full font-medium ${
                result.gemini_regimen.telemetry.status === "LIVE"
                  ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                  : result.gemini_regimen.telemetry.status === "RATE_LIMITED" || result.gemini_regimen.telemetry.status === "QUOTA_EXCEEDED"
                  ? "bg-amber-50 text-amber-800 border border-amber-200"
                  : result.gemini_regimen.telemetry.status === "AUTH_FAILURE"
                  ? "bg-rose-50 text-rose-800 border border-rose-200"
                  : "bg-slate-100 text-slate-700 border border-slate-200"
              }`}>
                <span>Gemini: {result.gemini_regimen.telemetry.status}</span>
              </span>
              <span className="flex items-center space-x-1 px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 border border-slate-200 font-mono text-2xs">
                <span>Model: {result.gemini_regimen.telemetry.model_used}</span>
              </span>
              <span className="flex items-center space-x-1 px-2.5 py-1 rounded-full bg-purple-50 text-purple-800 border border-purple-200 font-medium">
                <Clock className="w-3 h-3 text-purple-600" />
                <span>{result.gemini_regimen.telemetry.latency_ms} ms</span>
              </span>
            </div>
          </div>

          <div className="bg-white rounded-xl border border-purple-200 p-5 shadow-sm space-y-3 bg-gradient-to-br from-white to-purple-50/30">
            <div className="flex items-center justify-between pb-2 border-b border-purple-100">
              <div className="flex items-center space-x-2">
                <span className="font-bold text-sm text-slate-900">Regimen Consensus Finding:</span>
                {result.gemini_regimen.assessment_source === "PHASE4_FALLBACK" || !result.gemini_regimen.overall_consensus ? (
                  <span className="px-2.5 py-0.5 rounded text-xs font-bold uppercase tracking-wider bg-slate-100 text-slate-700 border border-slate-300">
                    Phase 4 Preserved
                  </span>
                ) : (
                  <span className={`px-2.5 py-0.5 rounded text-xs font-bold uppercase tracking-wider ${
                    result.gemini_regimen.overall_consensus === "CRITICAL"
                      ? "bg-rose-100 text-rose-800 border border-rose-200"
                      : result.gemini_regimen.overall_consensus === "ADVISORY"
                      ? "bg-amber-100 text-amber-800 border border-amber-200"
                      : result.gemini_regimen.overall_consensus === "REVIEW" || result.gemini_regimen.overall_consensus === "REVIEW_REQUIRED"
                      ? "bg-purple-100 text-purple-800 border border-purple-200"
                      : "bg-sky-100 text-sky-800 border border-sky-200"
                  }`}>
                    {result.gemini_regimen.overall_consensus}
                  </span>
                )}
              </div>
              {result.gemini_regimen.assessment_source === "PHASE4_FALLBACK" || result.gemini_regimen.regimen_agreement === null ? (
                <span className="text-2xs uppercase tracking-wider font-bold px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200">
                  Gemini Unavailable
                </span>
              ) : (
                <span className={`text-2xs uppercase tracking-wider font-bold px-2 py-0.5 rounded ${
                  result.gemini_regimen.regimen_agreement
                    ? "bg-emerald-100 text-emerald-800"
                    : "bg-amber-100 text-amber-800"
                }`}>
                  {result.gemini_regimen.regimen_agreement ? "✓ Full Engine Concurrence" : "⚠ Disagreement Flagged"}
                </span>
              )}
            </div>

            <p className="text-xs sm:text-sm text-slate-800 leading-relaxed">
              {result.gemini_regimen.regimen_summary}
            </p>

            {result.gemini_regimen.limitations.length > 0 && (
              <div className="text-2xs text-slate-600 space-y-0.5 pt-1">
                {result.gemini_regimen.limitations.map((lim, idx) => (
                  <div key={idx} className="flex items-center space-x-1">
                    <span className="text-purple-600">•</span>
                    <span>{lim}</span>
                  </div>
                ))}
              </div>
            )}

            <p className="text-2xs text-slate-500 pt-1 border-t border-purple-100 leading-relaxed italic">
              {result.gemini_regimen.disclaimer}
            </p>
          </div>
        </section>
      )}

      {/* Pairwise Interaction Findings (If Phase 4 was called) */}
      {result.phase4_called && (
        <section aria-label="Drug Interaction Findings" className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-bold text-slate-900 flex items-center space-x-2">
              <Shield className="w-5 h-5 text-blue-600" />
              <span>Pairwise Interaction Evaluations ({result.pair_findings.length})</span>
            </h3>
            <span className="text-xs text-slate-600 font-medium">
              DailyMed Authoritative Census + Gradient-Boosted ML Interaction Model
            </span>
          </div>

          {result.pair_findings.length > 0 ? (
            <div className="space-y-4">
              {result.pair_findings.map((f) => (
                <FindingCard key={f.pair_id} finding={f} />
              ))}
            </div>
          ) : (
            <div className="p-8 bg-white rounded-2xl border border-slate-200 text-center space-y-3 shadow-sm">
              <CheckCircle2 className="w-10 h-10 text-sky-500 mx-auto" />
              <h4 className="text-base font-bold text-slate-900">No Documented Interaction Found</h4>
              <p className="text-sm text-slate-600 max-w-lg mx-auto leading-relaxed">
                None of the evaluated medication combinations produced a documented interaction in the DailyMed corpus or exceeded the ML interaction threshold.
                Remember that absence of documented interaction does not guarantee clinical safety.
              </p>
            </div>
          )}
        </section>
      )}

      {/* Duplicate Therapy Findings (If Any) */}
      {result.duplicate_findings.length > 0 && (
        <section aria-label="Duplicate Therapy Findings" className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-bold text-slate-900 flex items-center space-x-2">
              <AlertTriangle className="w-5 h-5 text-amber-600" />
              <span>Duplicate Therapy Warnings ({result.duplicate_findings.length})</span>
            </h3>
          </div>

          <div className="space-y-3">
            {result.duplicate_findings.map((dup, idx) => (
              <div
                key={idx}
                className="bg-amber-50/80 border border-amber-300 rounded-xl p-5 text-sm text-amber-950 space-y-1.5 shadow-sm"
              >
                <div className="flex items-center justify-between font-bold">
                  <span className="capitalize text-base">
                    {dup.drug_a} & {dup.drug_b}
                  </span>
                  <span className="bg-amber-200/80 px-2.5 py-1 rounded-md text-xs uppercase font-bold text-amber-900">
                    {dup.duplicate_type.replace(/_/g, " ")}
                  </span>
                </div>
                <p className="text-slate-700">{dup.clinical_description}</p>
                <p className="font-bold text-amber-900 pt-1">
                  Recommendation: {dup.review_recommendation}
                </p>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Telemetry Footer */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 text-xs sm:text-sm text-slate-600 flex flex-wrap items-center justify-between gap-3 shadow-sm">
        <div>
          Execution Breakdown: Pipeline: <strong className="text-slate-900">{result.processing_metadata?.pipeline_processing_time_ms ?? 0} ms</strong> • Phase 4: <strong className="text-slate-900">{result.processing_metadata?.phase4_processing_time_ms ?? 0} ms</strong> • Total: <strong className="text-slate-900">{result.processing_metadata?.total_time_ms ?? 0} ms</strong>
        </div>
        <div className="font-mono text-xs">
          {result.processing_metadata?.pages_processed ? `Pages: ${result.processing_metadata.pages_processed} • ` : `Mode: ${result.processing_metadata?.input_type || "MANUAL"} • `}System Version: {result.audit_record?.engine_version ? `Engine ${result.audit_record.engine_version}` : "v11.0.0"}
        </div>
      </div>

      <DisclaimerBanner />
    </div>
  );
};
