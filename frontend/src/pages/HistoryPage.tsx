import React, { useState, useEffect } from "react";
import { History, Hash, Clock, FileText, ArrowRight, ExternalLink, ShieldCheck, Database, Info, RefreshCw } from "lucide-react";
import { SessionHistoryItem, AuditRecord, AnalysisSummaryItem, AnalyzeResponse } from "../types/api";
import { api } from "../services/api";
import { StatusBadge } from "../components/StatusBadge";

interface HistoryPageProps {
  sessionHistory: SessionHistoryItem[];
  onSelectHistoryItem: (item: SessionHistoryItem) => void;
  onSelectAnalysisResponse?: (resp: AnalyzeResponse) => void;
}

export const HistoryPage: React.FC<HistoryPageProps> = ({
  sessionHistory,
  onSelectHistoryItem,
  onSelectAnalysisResponse
}) => {
  const [persistentAnalyses, setPersistentAnalyses] = useState<AnalysisSummaryItem[]>([]);
  const [loadingPersistent, setLoadingPersistent] = useState<boolean>(false);
  const [selectedAudit, setSelectedAudit] = useState<AuditRecord | null>(null);
  const [loadingAudit, setLoadingAudit] = useState<boolean>(false);
  const [auditError, setAuditError] = useState<string | null>(null);

  const fetchPersistentHistory = async () => {
    setLoadingPersistent(true);
    try {
      const res = await api.listAnalyses(50, 0);
      setPersistentAnalyses(res.items || []);
    } catch {
      // Fallback to local session history if offline
    } finally {
      setLoadingPersistent(false);
    }
  };

  useEffect(() => {
    fetchPersistentHistory();
  }, []);

  const handleFetchAuditRecord = async (auditId: string) => {
    setLoadingAudit(true);
    setAuditError(null);
    try {
      const rec = await api.getAuditRecord(auditId);
      setSelectedAudit(rec);
    } catch (err: any) {
      setAuditError(err.message || "Failed to retrieve audit log from backend.");
    } finally {
      setLoadingAudit(false);
    }
  };

  const handleOpenPersistentItem = async (item: AnalysisSummaryItem) => {
    try {
      const fullDetail = await api.getAnalysisDetail(item.id);
      if (onSelectAnalysisResponse) {
        onSelectAnalysisResponse(fullDetail);
      }
    } catch (err) {
      // If error, inspect by session
    }
  };

  return (
    <div className="max-w-5xl 2xl:max-w-6xl mx-auto space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2 text-xs sm:text-sm font-bold text-slate-600 uppercase tracking-wider mb-1.5">
            <History className="w-4 h-4 sm:w-5 sm:h-5" />
            <span>Persistent Clinical Audit Trail & History</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-black text-slate-900 tracking-tight">
            Analysis History & Audit Log
          </h1>
          <p className="text-sm sm:text-base text-slate-600 mt-2 leading-relaxed">
            Review prescription safety analyses stored immutably in PostgreSQL and tamper-evident audit logs.
          </p>
        </div>

        <button
          onClick={fetchPersistentHistory}
          disabled={loadingPersistent}
          className="inline-flex items-center space-x-2 px-4 py-2 rounded-xl bg-white border border-slate-300 text-xs sm:text-sm font-bold text-slate-700 hover:bg-slate-50 transition shadow-sm"
        >
          <RefreshCw className={`w-4 h-4 ${loadingPersistent ? "animate-spin text-emerald-600" : ""}`} />
          <span>Refresh Records</span>
        </button>
      </div>

      {/* Persistence Scope Notice */}
      <div className="bg-emerald-50/70 border border-emerald-200 rounded-2xl p-5 text-xs sm:text-sm text-emerald-950 flex items-start space-x-3.5 shadow-sm">
        <Database className="w-5 h-5 text-emerald-700 flex-shrink-0 mt-0.5" />
        <div className="space-y-1 leading-relaxed">
          <span className="font-bold text-emerald-900">PostgreSQL Relational Persistence Active: </span>
          <p className="text-slate-700">
            Analyses, canonical drug mappings, and clinical findings are transactionally persisted to PostgreSQL.
            Audit records are dual-written to an append-only compliance log at{" "}
            <code className="bg-emerald-100 px-1.5 py-0.5 rounded font-mono text-xs text-emerald-900">data/metadata/safety_audit_log.jsonl</code>.
          </p>
        </div>
      </div>

      {/* Persistent Analyses List */}
      {persistentAnalyses.length > 0 ? (
        <div className="space-y-3">
          <div className="flex items-center justify-between text-xs font-bold text-slate-500 uppercase tracking-wider px-1">
            <span>Database Records ({persistentAnalyses.length})</span>
            <span>Execution Duration</span>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm divide-y divide-slate-100 overflow-hidden">
            {persistentAnalyses.map((item) => (
              <div
                key={item.id}
                onClick={() => handleOpenPersistentItem(item)}
                className="p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 hover:bg-slate-50 cursor-pointer transition"
              >
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="font-mono font-bold text-xs text-slate-900">
                      Req: {item.id.slice(0, 12)}...
                    </span>
                    <span className="bg-slate-100 px-2.5 py-1 rounded-md text-xs uppercase font-mono font-semibold text-slate-700 border border-slate-200">
                      {item.input_type}
                    </span>
                    <span className="text-xs text-slate-500">• {new Date(item.created_at).toLocaleTimeString()}</span>
                  </div>
                  <div className="text-xs sm:text-sm text-slate-600">
                    <strong>{item.medication_count}</strong> medication(s) •{" "}
                    <strong>{item.findings_count}</strong> interaction finding(s) •{" "}
                    <strong>{item.review_items_count}</strong> review item(s)
                  </div>
                </div>

                <div className="flex items-center space-x-4 self-end sm:self-center">
                  <StatusBadge
                    status={item.overall_status || (item.status === "REVIEW_REQUIRED" ? "REVIEW_REQUIRED" : "NO_DOCUMENTED_INTERACTION")}
                    size="sm"
                  />
                  <div className="text-right">
                    <span className="text-xs font-mono text-slate-500 block">{item.total_time_ms} ms</span>
                  </div>
                  <ArrowRight className="w-4 h-4 text-slate-400" />
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : sessionHistory.length > 0 ? (
        <div className="space-y-3">
          <div className="text-xs font-bold text-slate-500 uppercase tracking-wider px-1">
            Session Records ({sessionHistory.length})
          </div>
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm divide-y divide-slate-100 overflow-hidden">
            {sessionHistory.map((item) => (
              <div
                key={item.id}
                onClick={() => onSelectHistoryItem(item)}
                className="p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 hover:bg-slate-50 cursor-pointer transition"
              >
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono font-bold text-xs text-slate-900">
                      Req: {item.id.slice(0, 12)}...
                    </span>
                    <span className="bg-slate-100 px-2 py-0.5 rounded text-xs uppercase font-mono text-slate-700">
                      {item.inputType}
                    </span>
                    <span className="text-xs text-slate-400">• {item.timestamp}</span>
                  </div>
                  <div className="text-xs sm:text-sm text-slate-600">
                    <strong>{item.medicationCount}</strong> medication(s) •{" "}
                    <strong>{item.findingsCount}</strong> interaction finding(s)
                  </div>
                </div>
                <div className="flex items-center space-x-3">
                  <StatusBadge status={item.overallStatus} size="sm" />
                  <ArrowRight className="w-4 h-4 text-slate-400" />
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center space-y-3 shadow-sm">
          <FileText className="w-12 h-12 text-slate-300 mx-auto" />
          <h3 className="text-base font-bold text-slate-800">No Prescriptions Analyzed Yet</h3>
          <p className="text-xs sm:text-sm text-slate-500 max-w-sm mx-auto">
            Analyses conducted via the Analyze tab will be automatically recorded in the persistent PostgreSQL database and audit log.
          </p>
        </div>
      )}

      {/* Audit Record Inspection Modal / Drawer */}
      {selectedAudit && (
        <div className="bg-slate-900 text-white rounded-2xl p-6 space-y-4 shadow-xl border border-slate-700">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <ShieldCheck className="w-5 h-5 text-emerald-400" />
              <h3 className="font-bold text-base">Audit Record: {selectedAudit.audit_id}</h3>
            </div>
            <button
              onClick={() => setSelectedAudit(null)}
              className="text-xs text-slate-400 hover:text-white"
            >
              Close
            </button>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="bg-slate-800/80 p-3 rounded-lg">
              <span className="text-slate-400 block text-2xs">Engine Version</span>
              <span className="font-mono font-bold text-emerald-400">{selectedAudit.engine_version}</span>
            </div>
            <div className="bg-slate-800/80 p-3 rounded-lg">
              <span className="text-slate-400 block text-2xs">UTC Timestamp</span>
              <span className="font-mono text-slate-200">{selectedAudit.timestamp_utc.slice(0, 19)}</span>
            </div>
            <div className="bg-slate-800/80 p-3 rounded-lg">
              <span className="text-slate-400 block text-2xs">Critical Count</span>
              <span className="font-mono font-bold text-rose-400">{selectedAudit.critical_count}</span>
            </div>
            <div className="bg-slate-800/80 p-3 rounded-lg">
              <span className="text-slate-400 block text-2xs">Review Mandated</span>
              <span className="font-bold text-amber-400">{selectedAudit.requires_professional_review ? "YES" : "NO"}</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
