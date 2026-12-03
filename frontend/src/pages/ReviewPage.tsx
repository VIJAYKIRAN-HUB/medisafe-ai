import React, { useState, useEffect } from "react";
import { AlertCircle, HelpCircle, AlertTriangle, ShieldCheck, ArrowRight, Lock, CheckCircle2, XCircle, HelpCircle as QuestionIcon, RefreshCw, Send } from "lucide-react";
import { DisclaimerBanner } from "../components/DisclaimerBanner";
import { ReviewItem, AnalyzeResponse, ReviewItemDetail } from "../types/api";
import { ReviewItemCard } from "../components/ReviewItemCard";
import { api } from "../services/api";

interface ReviewPageProps {
  currentResult: AnalyzeResponse | null;
  onNavigate: (tab: string) => void;
}

export const ReviewPage: React.FC<ReviewPageProps> = ({ currentResult, onNavigate }) => {
  const [persistentQueue, setPersistentQueue] = useState<ReviewItemDetail[]>([]);
  const [loadingQueue, setLoadingQueue] = useState<boolean>(false);
  const [actionNotes, setActionNotes] = useState<Record<string, string>>({});
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const fetchQueue = async () => {
    setLoadingQueue(true);
    try {
      const items = await api.listReviewQueue();
      setPersistentQueue(items || []);
    } catch {
      // Fallback
    } finally {
      setLoadingQueue(false);
    }
  };

  useEffect(() => {
    fetchQueue();
  }, []);

  const handleAction = async (
    reviewId: string,
    action: "CONFIRMED" | "DISMISSED" | "NEEDS_MORE_INFORMATION"
  ) => {
    setActionSuccess(null);
    setActionError(null);
    try {
      const notes = actionNotes[reviewId] || "";
      await api.submitReviewAction(reviewId, action, notes);
      setActionSuccess(`Review action '${action}' successfully persisted to database audit trail.`);
      fetchQueue();
    } catch (err: any) {
      setActionError(err.message || "Failed to record review action.");
    }
  };

  const sessionReviewItems: ReviewItem[] = currentResult ? currentResult.review_items : [];

  return (
    <div className="max-w-5xl 2xl:max-w-6xl mx-auto space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2 text-xs sm:text-sm font-bold text-purple-700 uppercase tracking-wider mb-1.5">
            <AlertCircle className="w-4 h-4 sm:w-5 sm:h-5" />
            <span>Human-in-the-Loop Review Console</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-black text-slate-900 tracking-tight">
            Prescription Review & Verification Queue
          </h1>
          <p className="text-sm sm:text-base text-slate-600 mt-2 leading-relaxed">
            Inspection surface for unresolved candidates, ambiguous matching scores, or conflicting dosage parameters.
            Safety gate invariant: unverified items are withheld from Phase 4 execution.
          </p>
        </div>

        <button
          onClick={fetchQueue}
          disabled={loadingQueue}
          className="inline-flex items-center space-x-2 px-4 py-2 rounded-xl bg-white border border-slate-300 text-xs sm:text-sm font-bold text-slate-700 hover:bg-slate-50 transition shadow-sm"
        >
          <RefreshCw className={`w-4 h-4 ${loadingQueue ? "animate-spin text-purple-600" : ""}`} />
          <span>Refresh Queue</span>
        </button>
      </div>

      <DisclaimerBanner />

      {/* Phase 8 Human Review Governance Notice */}
      <div className="bg-purple-50/80 border border-purple-200 rounded-2xl p-5 text-xs sm:text-sm text-purple-950 flex items-start space-x-3.5 shadow-sm">
        <Lock className="w-5 h-5 text-purple-700 flex-shrink-0 mt-0.5" />
        <div className="space-y-1.5 leading-relaxed">
          <span className="font-bold text-purple-900">Clinical Review Governance Policy: </span>
          <p className="text-slate-700">
            Reviewer actions record additive clinical audit records (CONFIRMED, DISMISSED, or NEEDS_MORE_INFORMATION).
            In accordance with system safety constraints, a human review action never overwrites or mutates the original AI finding,
            preserving a full, tamper-evident audit record of automated vs. human decisions.
          </p>
        </div>
      </div>

      {actionSuccess && (
        <div className="p-4 bg-emerald-50 border border-emerald-300 rounded-xl text-xs sm:text-sm text-emerald-900 font-semibold flex items-center space-x-2">
          <CheckCircle2 className="w-5 h-5 text-emerald-600 flex-shrink-0" />
          <span>{actionSuccess}</span>
        </div>
      )}

      {actionError && (
        <div className="p-4 bg-rose-50 border border-rose-300 rounded-xl text-xs sm:text-sm text-rose-900 font-semibold flex items-center space-x-2">
          <AlertTriangle className="w-5 h-5 text-rose-600 flex-shrink-0" />
          <span>{actionError}</span>
        </div>
      )}

      {/* Persistent Review Queue */}
      {persistentQueue.length > 0 ? (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base sm:text-lg font-bold text-slate-900">
              Persistent Review Queue ({persistentQueue.length} cases)
            </h2>
            <span className="text-xs font-semibold text-purple-700 bg-purple-100 px-3 py-1 rounded-full">
              PostgreSQL Managed
            </span>
          </div>

          <div className="space-y-4">
            {persistentQueue.map((item) => (
              <div
                key={item.id}
                className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 space-y-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                  <div className="flex items-center space-x-2">
                    <span
                      className={`px-2.5 py-1 rounded-full text-xs font-bold ${
                        item.status === "UNRESOLVED"
                          ? "bg-rose-100 text-rose-800"
                          : item.status === "AMBIGUOUS"
                          ? "bg-amber-100 text-amber-800"
                          : "bg-purple-100 text-purple-800"
                      }`}
                    >
                      {item.status}
                    </span>
                    <span className="font-bold text-sm text-slate-900">
                      Raw Text: <code className="bg-slate-100 px-2 py-0.5 rounded font-mono">{item.raw_text}</code>
                    </span>
                  </div>
                  <span
                    className={`px-2.5 py-0.5 rounded text-xs font-bold ${
                      item.review_status === "REVIEWED"
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    Status: {item.review_status}
                  </span>
                </div>

                <div className="text-xs sm:text-sm text-slate-600">
                  <span className="font-bold text-slate-800">Review Reason: </span>
                  {item.reason}
                </div>

                {item.candidates && item.candidates.length > 0 && (
                  <div className="text-xs bg-slate-50 p-3 rounded-xl border border-slate-200 text-slate-700">
                    <span className="font-bold block mb-1">Potential Catalog Matches:</span>
                    <ul className="list-disc list-inside space-y-0.5">
                      {item.candidates.map((c, i) => (
                        <li key={i}>{c}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Previous Review Actions History */}
                {item.actions && item.actions.length > 0 && (
                  <div className="space-y-2 pt-2 border-t border-slate-100">
                    <span className="text-xs font-bold text-slate-700 uppercase tracking-wider block">
                      Reviewer Action History ({item.actions.length})
                    </span>
                    {item.actions.map((act) => (
                      <div key={act.id} className="text-xs bg-purple-50/70 p-3 rounded-lg border border-purple-200 text-purple-950 space-y-0.5">
                        <div className="flex items-center justify-between font-bold">
                          <span>Action: {act.action}</span>
                          <span className="text-purple-700">{act.reviewer_email} • {new Date(act.created_at).toLocaleTimeString()}</span>
                        </div>
                        {act.notes && <p className="text-slate-700 italic">"{act.notes}"</p>}
                      </div>
                    ))}
                  </div>
                )}

                {/* Review Action Controls */}
                {item.review_status !== "REVIEWED" && (
                  <div className="pt-3 border-t border-slate-100 space-y-3">
                    <input
                      type="text"
                      placeholder="Add pharmacist clinical review notes or chart justification..."
                      value={actionNotes[item.id] || ""}
                      onChange={(e) => setActionNotes({ ...actionNotes, [item.id]: e.target.value })}
                      className="w-full px-3.5 py-2 text-xs sm:text-sm rounded-xl border border-slate-300 focus:ring-2 focus:ring-purple-500 focus:border-purple-500 text-slate-900 bg-white"
                    />
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        onClick={() => handleAction(item.id, "CONFIRMED")}
                        className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs transition"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        <span>Confirm Prescription Identity</span>
                      </button>
                      <button
                        onClick={() => handleAction(item.id, "DISMISSED")}
                        className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-800 text-white font-bold text-xs transition"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                        <span>Dismiss Candidate</span>
                      </button>
                      <button
                        onClick={() => handleAction(item.id, "NEEDS_MORE_INFORMATION")}
                        className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white font-bold text-xs transition"
                      >
                        <QuestionIcon className="w-3.5 h-3.5" />
                        <span>Request Prescriber Clarification</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      ) : sessionReviewItems.length > 0 ? (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900">
              Active Session Review Items ({sessionReviewItems.length})
            </h2>
            <span className="text-xs text-slate-500 font-mono">
              Request: {currentResult?.request_id.slice(0, 8)}
            </span>
          </div>

          <div className="space-y-3">
            {sessionReviewItems.map((item, idx) => (
              <ReviewItemCard key={idx} item={item} />
            ))}
          </div>
        </div>
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center space-y-3 shadow-sm">
          <ShieldCheck className="w-12 h-12 text-emerald-500 mx-auto" />
          <h3 className="text-base sm:text-lg font-bold text-slate-800">
            No Active Ingestion Items Requiring Review
          </h3>
          <p className="text-xs sm:text-sm text-slate-500 max-w-md mx-auto leading-relaxed">
            All medication candidates in the active database queue have been verified. Any unresolved prescription candidates uploaded in future runs will automatically appear here.
          </p>
          <button
            onClick={() => onNavigate("analyze")}
            className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-xl bg-emerald-600 text-white font-bold text-xs sm:text-sm hover:bg-emerald-700 transition shadow-sm"
          >
            <span>Analyze a Regimen</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      )}
    </div>
  );
};
