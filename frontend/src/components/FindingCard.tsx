import React, { useState } from "react";
import { ChevronDown, ChevronUp, BookOpen, AlertCircle, Info, ShieldCheck, Sparkles } from "lucide-react";
import { PairFinding } from "../types/api";
import { StatusBadge } from "./StatusBadge";

interface FindingCardProps {
  finding: PairFinding;
}

export const FindingCard: React.FC<FindingCardProps> = ({ finding }) => {
  const [showEvidence, setShowEvidence] = useState<boolean>(true);

  const getBorderColor = () => {
    switch (finding.decision) {
      case "CRITICAL":
        return "border-l-4 border-l-rose-500 border-slate-200";
      case "ADVISORY":
        return "border-l-4 border-l-amber-500 border-slate-200";
      case "REVIEW":
        return "border-l-4 border-l-purple-500 border-slate-200";
      case "NO_DOCUMENTED_INTERACTION":
      default:
        return "border-l-4 border-l-sky-500 border-slate-200";
    }
  };

  return (
    <article
      className={`rounded-lg border bg-white shadow-sm p-4 sm:p-5 transition-smooth ${getBorderColor()}`}
      aria-label={`Interaction between ${finding.drug_a_canonical} and ${finding.drug_b_canonical}`}
    >
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 mb-3">
        {/* Pair Header */}
        <div>
          <div className="flex items-center space-x-2">
            <h4 className="text-base sm:text-lg font-bold text-slate-900 capitalize">
              {finding.drug_a_canonical} <span className="text-slate-400 font-normal">×</span> {finding.drug_b_canonical}
            </h4>
          </div>
          <p className="text-xs text-slate-700 mt-0.5">
            Pair Identifier: <span className="font-mono text-slate-700">{finding.pair_id}</span>
          </p>
        </div>

        {/* Severity Badge */}
        <div className="self-start sm:self-auto">
          <StatusBadge status={finding.decision} size="md" />
        </div>
      </div>

      {/* Explanation Summary */}
      {finding.explanation_summary && (
        <div className="text-sm text-slate-700 leading-relaxed mb-3 p-3 bg-slate-50 rounded-md border border-slate-100">
          <p className="font-medium text-slate-900 mb-1">Clinical Assessment Summary:</p>
          <p>{finding.explanation_summary}</p>
        </div>
      )}

      {/* Toggle Evidence & Rationale */}
      <div className="pt-2 border-t border-slate-100 flex items-center justify-between">
        <span className="text-xs font-semibold text-slate-700 flex items-center space-x-1.5">
          <BookOpen className="w-3.5 h-3.5 text-slate-500" />
          <span>Evidence Basis & Verification</span>
        </span>
        <button
          onClick={() => setShowEvidence(!showEvidence)}
          className="text-xs font-medium text-emerald-800 hover:text-emerald-900 flex items-center space-x-1"
          aria-expanded={showEvidence}
        >
          <span>{showEvidence ? "Hide Details" : "Show Details"}</span>
          {showEvidence ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
        </button>
      </div>

      {showEvidence && (
        <div className="mt-3 space-y-3 text-xs">
          {/* DailyMed Evidence Section */}
          <div className="p-3 rounded-md bg-slate-50 border border-slate-200">
            <div className="flex items-center justify-between mb-1.5">
              <span className="font-semibold text-slate-900">Authoritative DailyMed Corpus:</span>
              <span className="px-2 py-0.5 rounded text-2xs font-bold uppercase tracking-wider bg-white border border-slate-200 text-slate-700">
                {finding.evidence_status.replace(/_/g, " ")}
              </span>
            </div>
            {finding.clinical_evidence.length > 0 ? (
              <ul className="list-disc list-inside space-y-1 text-slate-700">
                {finding.clinical_evidence.map((ev, i) => (
                  <li key={i} className="leading-relaxed">{ev}</li>
                ))}
              </ul>
            ) : (
              <p className="text-slate-700 italic">
                No active interaction outcome indexed in current FDA DailyMed dataset census.
              </p>
            )}
          </div>

          {/* Why Flagged / Hazards */}
          {finding.why_flagged.length > 0 && (
            <div className="p-3 rounded-md bg-amber-50/70 border border-amber-200 text-amber-900">
              <span className="font-semibold text-amber-950 block mb-1">Identified Clinical Hazards:</span>
              <ul className="list-disc list-inside space-y-0.5">
                {finding.why_flagged.map((hazard, i) => (
                  <li key={i}>{hazard}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Uncertainty & Sparsity Notes */}
          {finding.uncertainty_notes.length > 0 && (
            <div className="p-3 rounded-md bg-purple-50/70 border border-purple-200 text-purple-900">
              <span className="font-semibold text-purple-950 block mb-1">Uncertainty & Sparsity Evaluation:</span>
              <ul className="list-disc list-inside space-y-0.5">
                {finding.uncertainty_notes.map((note, i) => (
                  <li key={i}>{note}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Live Evidence (Phase 11: RxNorm & openFDA Integration) */}
          {finding.live_evidence && (
            <div className="p-3 rounded-md bg-blue-50/70 border border-blue-200 text-blue-950 space-y-2">
              <div className="flex items-center justify-between font-semibold">
                <span className="flex items-center space-x-1.5 text-blue-900">
                  <ShieldCheck className="w-3.5 h-3.5 text-blue-700" />
                  <span>Live FDA & NLM Evidence Synthesis:</span>
                </span>
                <span className="px-2 py-0.5 rounded text-2xs font-bold uppercase tracking-wider bg-white border border-blue-200 text-blue-800">
                  {finding.live_evidence.pair_evidence_status.replace(/_/g, " ")}
                </span>
              </div>

              {finding.live_evidence.reconciliation_summary && (
                <p className="text-slate-800 leading-relaxed text-xs">
                  {finding.live_evidence.reconciliation_summary}
                </p>
              )}

              {/* Direct FDA Label Evidence Items */}
              {finding.live_evidence.fda_evidence_items.length > 0 && (
                <div className="space-y-1.5 pt-1">
                  <span className="font-semibold text-slate-900 block text-2xs uppercase tracking-wide">
                    Documented Excerpts from FDA Product Labels:
                  </span>
                  {finding.live_evidence.fda_evidence_items.map((item, idx) => (
                    <div key={idx} className="bg-white p-2.5 rounded border border-blue-100 text-2xs text-slate-700 space-y-1">
                      <div className="flex items-center justify-between font-medium text-blue-900">
                        <span>{item.title} ({item.evidence_type})</span>
                        {item.source_url && (
                          <a
                            href={item.source_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-blue-600 hover:underline"
                          >
                            View Source SPL ↗
                          </a>
                        )}
                      </div>
                      <p className="italic text-slate-800">"{item.summary}"</p>
                      <div className="text-slate-600 text-2xs">
                        Retrieved: {new Date(item.retrieved_at).toLocaleDateString()} {item.stale ? "(cached fallback)" : ""}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {finding.live_evidence.limitations.length > 0 && (
                <div className="text-slate-600 text-2xs italic pt-1">
                  Note: {finding.live_evidence.limitations.join(" ")}
                </div>
              )}
            </div>
          )}

          {/* Gemini AI Reasoning & Reconciliation */}
          {finding.gemini && (
            <div className="p-3 bg-gradient-to-r from-purple-50/70 to-indigo-50/70 rounded-md border border-purple-200 text-xs space-y-2 mb-3">
              <div className="flex items-center justify-between font-bold">
                <span className="flex items-center space-x-1.5 text-purple-900">
                  <Sparkles className="w-4 h-4 text-purple-600" />
                  <span>Gemini AI Clinical Reasoning:</span>
                </span>
                <div className="flex items-center space-x-2">
                  {finding.gemini.assessment_source === "PHASE4_FALLBACK" ? (
                    <span className="px-2 py-0.5 rounded text-2xs font-bold uppercase tracking-wider bg-slate-100 text-slate-700 border border-slate-300">
                      Phase 4 Preserved (Gemini Unavailable)
                    </span>
                  ) : (
                    <>
                      <span className={`px-2 py-0.5 rounded text-2xs font-bold uppercase tracking-wider ${
                        finding.gemini.gemini_agreement
                          ? "bg-emerald-100 text-emerald-800 border border-emerald-200"
                          : "bg-amber-100 text-amber-800 border border-amber-200"
                      }`}>
                        {finding.gemini.gemini_agreement ? "✓ Concurs with Phase 4" : "⚠ Assessment Disagreement"}
                      </span>
                      {finding.gemini.assessment && (
                        <span className="px-2 py-0.5 rounded text-2xs font-bold uppercase tracking-wider bg-purple-100 text-purple-800">
                          {finding.gemini.assessment}
                        </span>
                      )}
                    </>
                  )}
                </div>
              </div>

              <p className="text-slate-800 leading-relaxed">{finding.gemini.reasoning_summary}</p>

              {finding.gemini.pharmacological_mechanism && (
                <div className="text-slate-700 text-2xs bg-white/80 p-2 rounded border border-purple-100">
                  <strong>Pharmacological Mechanism:</strong> {finding.gemini.pharmacological_mechanism}
                </div>
              )}

              {finding.gemini.inconsistencies_detected.length > 0 && (
                <div className="text-amber-800 text-2xs bg-amber-50 p-2 rounded border border-amber-200">
                  <strong>Identified Inconsistency:</strong> {finding.gemini.inconsistencies_detected.join("; ")}
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between text-2xs text-slate-500 pt-1 border-t border-purple-100">
                {finding.gemini.confidence_rating ? (
                  <span>Self-Reported Confidence: <strong>{finding.gemini.confidence_rating}</strong> (Subjective rating, not statistical accuracy)</span>
                ) : (
                  <span>Assessment Source: <strong>{finding.gemini.assessment_source}</strong></span>
                )}
                <span className="italic">Multi-Agent Consensus Layer</span>
              </div>
            </div>
          )}

          <div className="flex items-center justify-between text-2xs text-slate-700 pt-1">
            <span>Confidence Rating: <strong>{finding.confidence.replace(/_/g, " ")}</strong></span>
            {finding.model_probability !== undefined && finding.model_probability !== null && (
              <span>Model Probability: {(finding.model_probability * 100).toFixed(1)}%</span>
            )}
            <span className="text-amber-800 font-medium flex items-center">
              <AlertCircle className="w-3 h-3 mr-0.5 inline" />
              Clinician Review Mandated
            </span>
          </div>
        </div>
      )}
    </article>
  );
};
