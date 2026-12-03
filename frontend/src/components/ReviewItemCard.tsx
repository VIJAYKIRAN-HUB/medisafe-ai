import React from "react";
import { HelpCircle, AlertTriangle, XCircle, FileQuestion, ArrowRight } from "lucide-react";
import { ReviewItem } from "../types/api";

interface ReviewItemCardProps {
  item: ReviewItem;
}

export const ReviewItemCard: React.FC<ReviewItemCardProps> = ({ item }) => {
  const getStatusBadge = () => {
    switch (item.status) {
      case "AMBIGUOUS":
        return {
          label: "AMBIGUOUS MATCH",
          icon: HelpCircle,
          bg: "bg-purple-100 text-purple-800 border-purple-300"
        };
      case "UNRESOLVED":
        return {
          label: "UNRESOLVED DRUG",
          icon: FileQuestion,
          bg: "bg-amber-100 text-amber-800 border-amber-300"
        };
      case "CONFLICT":
        return {
          label: "REGIMEN CONFLICT",
          icon: AlertTriangle,
          bg: "bg-rose-100 text-rose-800 border-rose-300"
        };
      case "INVALID":
        return {
          label: "INVALID TEXT",
          icon: XCircle,
          bg: "bg-slate-200 text-slate-700 border-slate-300"
        };
      default:
        return {
          label: item.status,
          icon: HelpCircle,
          bg: "bg-slate-100 text-slate-700 border-slate-200"
        };
    }
  };

  const badge = getStatusBadge();
  const Icon = badge.icon;

  return (
    <div className="rounded-lg border border-slate-200 bg-white shadow-sm p-4 space-y-3">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div className="flex items-center space-x-2">
          <span
            className={`inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full text-xs font-bold border ${badge.bg}`}
          >
            <Icon className="w-3.5 h-3.5" />
            <span>{badge.label}</span>
          </span>
          {item.source_page && (
            <span className="text-xs text-slate-700 font-medium">Page {item.source_page}</span>
          )}
        </div>
        {item.candidate_id && (
          <span className="text-2xs font-mono text-slate-700 truncate max-w-xs">
            ID: {item.candidate_id}
          </span>
        )}
      </div>

      <div className="bg-slate-50 p-2.5 rounded border border-slate-200">
        <span className="text-2xs font-bold uppercase tracking-wider text-slate-700 block mb-0.5">
          Extracted Raw Candidate Text
        </span>
        <p className="font-mono text-sm text-slate-900 font-semibold break-words">
          "{item.raw_text}"
        </p>
      </div>

      <div className="text-xs text-slate-700 space-y-1">
        <p>
          <span className="font-semibold text-slate-900">Safety Invariant Guard: </span>
          {item.reason}
        </p>
      </div>

      {item.candidates && item.candidates.length > 0 && (
        <div className="pt-2 border-t border-slate-100">
          <span className="text-xs font-semibold text-slate-700 block mb-1">
            Potential Catalog Matches:
          </span>
          <div className="flex flex-wrap gap-1.5">
            {item.candidates.map((cand, idx) => (
              <span
                key={idx}
                className="inline-flex items-center text-xs bg-purple-50 text-purple-700 border border-purple-200 px-2 py-0.5 rounded font-mono"
              >
                <ArrowRight className="w-3 h-3 mr-1 text-purple-400" />
                {cand}
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="bg-amber-50/70 border border-amber-200 rounded p-2 text-2xs text-amber-900 flex items-center justify-between">
        <span>Phase 4 Handoff Status: <strong>BLOCKED</strong></span>
        <span className="italic">Manual verification required in clinical workflow</span>
      </div>
    </div>
  );
};
