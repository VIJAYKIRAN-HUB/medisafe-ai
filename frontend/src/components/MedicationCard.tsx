import React, { useState } from "react";
import { Pill, ChevronDown, ChevronUp, MapPin, AlertCircle, FileText } from "lucide-react";
import { ResolvedMedication } from "../types/api";

interface MedicationCardProps {
  medication: ResolvedMedication;
}

export const MedicationCard: React.FC<MedicationCardProps> = ({ medication }) => {
  const [expanded, setExpanded] = useState<boolean>(false);

  return (
    <div
      className={`rounded-lg border bg-white shadow-sm transition-smooth ${
        medication.has_conflict || medication.requires_review
          ? "border-amber-300 ring-1 ring-amber-100"
          : "border-slate-200"
      }`}
    >
      <div className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-start space-x-3">
          <div
            className={`w-9 h-9 rounded-lg flex items-center justify-center flex-shrink-0 ${
              medication.has_conflict
                ? "bg-amber-100 text-amber-700"
                : "bg-emerald-100 text-emerald-700"
            }`}
          >
            <Pill className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center space-x-2">
              <h4 className="font-bold text-slate-900 capitalize text-base">
                {medication.canonical_name}
              </h4>
              {medication.display_name && medication.display_name.toLowerCase() !== medication.canonical_name && (
                <span className="text-xs text-slate-700 font-medium">({medication.display_name})</span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2 mt-1 text-xs text-slate-700">
              {medication.strengths.length > 0 && (
                <span className="bg-slate-100 text-slate-700 px-2 py-0.5 rounded font-medium">
                  {medication.strengths.join(", ")}
                </span>
              )}
              {medication.frequencies.length > 0 && (
                <span className="bg-slate-100 text-slate-700 px-2 py-0.5 rounded">
                  {medication.frequencies.join(", ")}
                </span>
              )}
              <span className="text-slate-700">
                {medication.occurrence_count} occurrence{medication.occurrence_count > 1 ? "s" : ""}
              </span>
              {medication.pubchem_cid && (
                <span className="text-slate-700">CID: {medication.pubchem_cid}</span>
              )}
            </div>
          </div>
        </div>

        {/* Action / Conflict Warnings */}
        <div className="flex items-center space-x-2 self-end sm:self-center">
          {medication.has_conflict && (
            <span className="inline-flex items-center text-xs font-semibold text-amber-700 bg-amber-50 border border-amber-200 px-2 py-1 rounded">
              <AlertCircle className="w-3.5 h-3.5 mr-1" />
              Conflict Flagged
            </span>
          )}
          <button
            onClick={() => setExpanded(!expanded)}
            className="flex items-center space-x-1 text-xs font-medium text-slate-800 hover:text-slate-900 bg-slate-50 hover:bg-slate-100 border border-slate-200 px-2.5 py-1.5 rounded transition"
            aria-expanded={expanded}
          >
            <span>{expanded ? "Hide Details" : "View Source Provenance"}</span>
            {expanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>
        </div>
      </div>

      {/* Expanded Provenance / Occurrence Breakdown */}
      {expanded && (
        <div className="border-t border-slate-100 bg-slate-50/70 p-4 rounded-b-lg space-y-3">
          {medication.review_reasons.length > 0 && (
            <div className="p-2.5 bg-amber-50 border border-amber-200 rounded text-xs text-amber-800">
              <span className="font-semibold">Review Reason: </span>
              {medication.review_reasons.join(" | ")}
            </div>
          )}

          <div className="text-xs font-semibold text-slate-700 uppercase tracking-wider">
            Source Text & Spatial Provenance
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {medication.occurrences.map((occ, idx) => (
              <div
                key={idx}
                className="bg-white p-2.5 rounded border border-slate-200 text-xs text-slate-700 space-y-1"
              >
                <div className="flex items-center justify-between text-slate-900 font-medium">
                  <span className="flex items-center space-x-1">
                    <FileText className="w-3.5 h-3.5 text-slate-400" />
                    <span>Occurrence #{idx + 1}</span>
                  </span>
                  {occ.source_page && (
                    <span className="bg-slate-100 px-1.5 py-0.5 rounded text-2xs text-slate-600">
                      Page {occ.source_page}
                    </span>
                  )}
                </div>
                <div className="font-mono text-slate-800 bg-slate-50 p-1.5 rounded text-2xs break-words">
                  "{occ.raw_text}"
                </div>
                <div className="flex items-center justify-between text-2xs text-slate-500 pt-1">
                  <span>Candidate: {occ.candidate_drug || "Exact Match"}</span>
                  {occ.ocr_confidence !== undefined && occ.ocr_confidence !== null && (
                    <span>OCR Conf: {Math.round(occ.ocr_confidence * 100)}%</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
