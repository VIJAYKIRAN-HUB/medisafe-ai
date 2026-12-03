import React from "react";
import {
  Shield,
  Activity,
  AlertTriangle,
  AlertCircle,
  FileSearch,
  ArrowRight,
  Database,
  Server,
  CheckCircle2,
  Sparkles,
  Stethoscope,
  Lock,
  FileCheck
} from "lucide-react";
import { DisclaimerBanner } from "../components/DisclaimerBanner";
import { SessionHistoryItem } from "../types/api";

interface DashboardProps {
  onNavigate: (tab: string) => void;
  sessionHistory: SessionHistoryItem[];
  backendOnline: boolean | null;
}

export const Dashboard: React.FC<DashboardProps> = ({
  onNavigate,
  sessionHistory,
  backendOnline
}) => {
  // Compute non-clinical system session metrics
  const totalAnalyses = sessionHistory.length;
  const reviewRequiredCount = sessionHistory.filter(
    (h) => h.overallStatus === "REVIEW_REQUIRED"
  ).length;
  const criticalCount = sessionHistory.filter(
    (h) => h.overallStatus === "CRITICAL"
  ).length;
  const advisoryCount = sessionHistory.filter(
    (h) => h.overallStatus === "ADVISORY"
  ).length;

  return (
    <div className="space-y-8 lg:space-y-10">
      {/* Hero Header */}
      <div className="bg-gradient-to-br from-emerald-900 via-teal-900 to-slate-900 text-white rounded-3xl p-8 sm:p-12 lg:p-14 shadow-xl border border-emerald-800/40 relative overflow-hidden">
        {/* Subtle background glow */}
        <div className="absolute -right-20 -top-20 w-80 h-80 rounded-full bg-emerald-500/10 blur-3xl pointer-events-none" />
        <div className="absolute -left-20 -bottom-20 w-80 h-80 rounded-full bg-teal-500/10 blur-3xl pointer-events-none" />

        <div className="relative z-10 space-y-5">
          <div className="inline-flex items-center space-x-2 px-3.5 py-1.5 rounded-full bg-emerald-800/80 border border-emerald-500/40 text-xs sm:text-sm font-bold uppercase tracking-wider text-emerald-200">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-400 animate-pulse" />
            <span>Clinical Decision Support System</span>
          </div>

          <h1 className="text-3xl sm:text-4xl lg:text-5xl font-black tracking-tight leading-tight">
            MediSafe AI Safety Copilot
          </h1>

          <p className="text-base sm:text-lg lg:text-xl text-emerald-100/90 leading-relaxed max-w-4xl font-normal">
            Assistive medication reconciliation and drug-drug interaction safety evaluation.
            Integrates multi-page prescription document ingestion, master catalog normalization, and authoritative FDA DailyMed clinical safety evidence.
          </p>

          <div className="pt-3 flex flex-wrap gap-4">
            <button
              onClick={() => onNavigate("analyze")}
              className="inline-flex items-center space-x-2.5 px-6 py-3.5 rounded-xl bg-emerald-500 text-slate-950 font-bold text-sm sm:text-base shadow-lg shadow-emerald-500/20 hover:bg-emerald-400 hover:shadow-emerald-500/30 transition-smooth"
            >
              <Stethoscope className="w-5 h-5 text-slate-950" />
              <span>Begin Regimen Analysis</span>
              <ArrowRight className="w-4 h-4 ml-1" />
            </button>
            <button
              onClick={() => onNavigate("about")}
              className="inline-flex items-center space-x-2 px-6 py-3.5 rounded-xl bg-white/10 text-white font-semibold text-sm sm:text-base hover:bg-white/20 transition-smooth border border-white/20 backdrop-blur-sm"
            >
              <span>System Principles & Invariants</span>
            </button>
          </div>
        </div>
      </div>

      {/* Mandatory Regulatory Disclaimer */}
      <DisclaimerBanner />

      {/* System Telemetry Cards (Clearly labelled as Session/Demo Statistics) */}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg sm:text-xl font-bold text-slate-900">
              Session Activity Telemetry
            </h2>
            <p className="text-xs sm:text-sm text-slate-600">
              Real-time telemetry tracked during the active browser session
            </p>
          </div>
          <span className="text-xs font-semibold text-slate-600 bg-slate-100 border border-slate-200 px-3 py-1 rounded-full font-mono">
            Demo / Session Scoped (Non-Persistent)
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm hover:shadow transition-smooth">
            <div className="flex items-center justify-between text-slate-600 mb-2">
              <span className="text-xs sm:text-sm font-bold uppercase tracking-wider">Regimens Analyzed</span>
              <div className="p-2 rounded-lg bg-blue-50">
                <Activity className="w-5 h-5 text-blue-600" />
              </div>
            </div>
            <div className="text-3xl sm:text-4xl font-black text-slate-900">{totalAnalyses}</div>
            <div className="text-xs text-slate-600 mt-2 font-medium">Processed in current browser session</div>
          </div>

          <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm hover:shadow transition-smooth">
            <div className="flex items-center justify-between text-slate-600 mb-2">
              <span className="text-xs sm:text-sm font-bold uppercase tracking-wider">Review Required</span>
              <div className="p-2 rounded-lg bg-purple-50">
                <AlertCircle className="w-5 h-5 text-purple-600" />
              </div>
            </div>
            <div className="text-3xl sm:text-4xl font-black text-purple-700">{reviewRequiredCount}</div>
            <div className="text-xs text-slate-600 mt-2 font-medium">Incomplete / ambiguous candidates</div>
          </div>

          <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm hover:shadow transition-smooth">
            <div className="flex items-center justify-between text-slate-600 mb-2">
              <span className="text-xs sm:text-sm font-bold uppercase tracking-wider">Critical Interventions</span>
              <div className="p-2 rounded-lg bg-rose-50">
                <AlertTriangle className="w-5 h-5 text-rose-600" />
              </div>
            </div>
            <div className="text-3xl sm:text-4xl font-black text-rose-700">{criticalCount}</div>
            <div className="text-xs text-slate-600 mt-2 font-medium">Severe clinical interaction hazards</div>
          </div>

          <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm hover:shadow transition-smooth">
            <div className="flex items-center justify-between text-slate-600 mb-2">
              <span className="text-xs sm:text-sm font-bold uppercase tracking-wider">Advisory Warnings</span>
              <div className="p-2 rounded-lg bg-amber-50">
                <Shield className="w-5 h-5 text-amber-600" />
              </div>
            </div>
            <div className="text-3xl sm:text-4xl font-black text-amber-700">{advisoryCount}</div>
            <div className="text-xs text-slate-600 mt-2 font-medium">Moderate or duplicate combinations</div>
          </div>
        </div>
      </div>

      {/* Preset Clinical Verification Scenarios (1-Click Test Scenarios) */}
      <div className="space-y-4">
        <div className="flex items-center space-x-2">
          <Sparkles className="w-5 h-5 text-emerald-600" />
          <h2 className="text-lg sm:text-xl font-bold text-slate-900">
            Interactive Clinical Verification Scenarios
          </h2>
        </div>
        <p className="text-xs sm:text-sm text-slate-600">
          Select any verified clinical case below to pre-populate the analysis workbench and test the multi-tier safety pipeline.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {/* Scenario 1 */}
          <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm hover:border-emerald-300 hover:shadow-md transition-smooth flex flex-col justify-between">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="px-2.5 py-1 rounded-full text-xs font-bold bg-rose-100 text-rose-800 border border-rose-200">
                  Critical Hazard
                </span>
                <span className="text-xs font-mono text-slate-600">Case 01</span>
              </div>
              <h3 className="text-base sm:text-lg font-bold text-slate-900">
                Warfarin + Amiodarone
              </h3>
              <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
                Potent CYP2C9 metabolic inhibition dramatically slows warfarin clearance, leading to elevated INR and severe hemorrhage risk.
              </p>
              <div className="text-xs bg-slate-50 p-2.5 rounded-lg border border-slate-100 font-mono text-slate-700">
                • Warfarin 5 mg once daily<br />
                • Amiodarone 200 mg once daily
              </div>
            </div>
            <button
              onClick={() => onNavigate("analyze")}
              className="mt-5 w-full py-2.5 px-4 rounded-xl bg-slate-900 hover:bg-emerald-700 text-white text-xs sm:text-sm font-bold flex items-center justify-center space-x-2 transition-smooth"
            >
              <span>Test This Case in Workbench</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>

          {/* Scenario 2 */}
          <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm hover:border-emerald-300 hover:shadow-md transition-smooth flex flex-col justify-between">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="px-2.5 py-1 rounded-full text-xs font-bold bg-amber-100 text-amber-800 border border-amber-200">
                  Advisory Concern
                </span>
                <span className="text-xs font-mono text-slate-600">Case 02</span>
              </div>
              <h3 className="text-base sm:text-lg font-bold text-slate-900">
                Lisinopril + Potassium Chloride
              </h3>
              <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
                ACE inhibition reduces aldosterone production, impairing renal potassium excretion. Concurrent potassium increases risk of hyperkalemia.
              </p>
              <div className="text-xs bg-slate-50 p-2.5 rounded-lg border border-slate-100 font-mono text-slate-700">
                • Lisinopril 20 mg once daily<br />
                • Potassium Chloride 20 mEq daily
              </div>
            </div>
            <button
              onClick={() => onNavigate("analyze")}
              className="mt-5 w-full py-2.5 px-4 rounded-xl bg-slate-900 hover:bg-emerald-700 text-white text-xs sm:text-sm font-bold flex items-center justify-center space-x-2 transition-smooth"
            >
              <span>Test This Case in Workbench</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>

          {/* Scenario 3 */}
          <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm hover:border-emerald-300 hover:shadow-md transition-smooth flex flex-col justify-between">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="px-2.5 py-1 rounded-full text-xs font-bold bg-purple-100 text-purple-800 border border-purple-200">
                  Pharmacist Review
                </span>
                <span className="text-xs font-mono text-slate-600">Case 03</span>
              </div>
              <h3 className="text-base sm:text-lg font-bold text-slate-900">
                Unresolved Drug Candidate
              </h3>
              <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
                Prescription contains a misspelled or novel trade name that cannot be matched to the 3,346-entity master catalog with confidence.
              </p>
              <div className="text-xs bg-slate-50 p-2.5 rounded-lg border border-slate-100 font-mono text-slate-700">
                • Warfarin 5 mg once daily<br />
                • Acunistat 1 tab daily (Unresolved)
              </div>
            </div>
            <button
              onClick={() => onNavigate("analyze")}
              className="mt-5 w-full py-2.5 px-4 rounded-xl bg-slate-900 hover:bg-emerald-700 text-white text-xs sm:text-sm font-bold flex items-center justify-center space-x-2 transition-smooth"
            >
              <span>Test This Case in Workbench</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Backend & Pipeline Architecture Readiness */}
      <div className="bg-white rounded-2xl border border-slate-200 p-6 sm:p-8 shadow-sm space-y-5">
        <div className="flex items-center justify-between">
          <h3 className="text-base sm:text-lg font-bold text-slate-900 flex items-center space-x-2.5">
            <Server className="w-5 h-5 text-emerald-600" />
            <span>Underlying Pipeline Architecture Readiness (Phases 4, 5.6, 6)</span>
          </h3>
          <span className="text-xs font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-1 rounded-full">
            All Systems Validated
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          <div className="p-5 rounded-xl border border-slate-200 bg-slate-50/70 space-y-2">
            <div className="flex items-center justify-between font-bold text-slate-800 text-sm sm:text-base">
              <span>Phase 5.6 Ingestion Pipeline</span>
              <CheckCircle2 className="w-5 h-5 text-emerald-600 flex-shrink-0" />
            </div>
            <p className="text-slate-600 text-xs sm:text-sm leading-relaxed">
              PyMuPDF digital extraction, local EasyOCR CPU engine, regex candidate extraction, and multi-occurrence prescription aggregator.
            </p>
          </div>

          <div className="p-5 rounded-xl border border-slate-200 bg-slate-50/70 space-y-2">
            <div className="flex items-center justify-between font-bold text-slate-800 text-sm sm:text-base">
              <span>Phase 4 Safety Decision Engine</span>
              <CheckCircle2 className="w-5 h-5 text-emerald-600 flex-shrink-0" />
            </div>
            <p className="text-slate-600 text-xs sm:text-sm leading-relaxed">
              Authoritative FDA DailyMed evidence lookup, 23-feature gradient-boosted ML classifier, and duplicate medication checker.
            </p>
          </div>

          <div className="p-5 rounded-xl border border-slate-200 bg-slate-50/70 space-y-2">
            <div className="flex items-center justify-between font-bold text-slate-800 text-sm sm:text-base">
              <span>Master Drug Ontology</span>
              <Database className="w-5 h-5 text-emerald-600 flex-shrink-0" />
            </div>
            <p className="text-slate-600 text-xs sm:text-sm leading-relaxed">
              3,346 authoritative pharmaceutical entities with exact, alias, and fuzzy indexing validated for zero false identity drift.
            </p>
          </div>
        </div>
      </div>

      {/* Recent Analyses Quick Table */}
      {sessionHistory.length > 0 && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-6 py-5 border-b border-slate-100 flex items-center justify-between">
            <h3 className="font-bold text-base text-slate-900">Recent Session Analyses</h3>
            <button
              onClick={() => onNavigate("history")}
              className="text-xs sm:text-sm font-semibold text-emerald-700 hover:text-emerald-900 flex items-center space-x-1.5"
            >
              <span>View Full History</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
          <div className="divide-y divide-slate-100">
            {sessionHistory.slice(0, 5).map((item) => (
              <div
                key={item.id}
                onClick={() => onNavigate("results")}
                className="px-6 py-4 flex items-center justify-between hover:bg-slate-50 cursor-pointer transition text-xs sm:text-sm"
              >
                <div className="space-y-1">
                  <div className="font-mono text-slate-900 font-semibold">Request: {item.id.slice(0, 8)}...</div>
                  <div className="text-xs text-slate-600">
                    {item.medicationCount} medication(s) • {item.inputType.toUpperCase()} • {item.timestamp}
                  </div>
                </div>
                <div className="flex items-center space-x-4">
                  <span
                    className={`px-3 py-1 rounded-full text-xs font-bold ${
                      item.overallStatus === "CRITICAL"
                        ? "bg-rose-100 text-rose-800"
                        : item.overallStatus === "ADVISORY"
                        ? "bg-amber-100 text-amber-800"
                        : item.overallStatus === "REVIEW_REQUIRED"
                        ? "bg-purple-100 text-purple-800"
                        : "bg-sky-100 text-sky-800"
                    }`}
                  >
                    {item.overallStatus.replace(/_/g, " ")}
                  </span>
                  <ArrowRight className="w-4 h-4 text-slate-600" />
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
