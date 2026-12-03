import React from "react";
import { Shield, BookOpen, Database, Lock, AlertCircle, CheckCircle2, Cpu } from "lucide-react";
import { DisclaimerBanner } from "../components/DisclaimerBanner";

export const AboutPage: React.FC = () => {
  return (
    <div className="max-w-5xl 2xl:max-w-6xl mx-auto space-y-8">
      <div>
        <div className="flex items-center space-x-2 text-xs sm:text-sm font-bold text-emerald-700 uppercase tracking-wider mb-1.5">
          <Shield className="w-4 h-4 sm:w-5 sm:h-5" />
          <span>Governance & Safety Architecture</span>
        </div>
        <h1 className="text-2xl sm:text-3xl font-black text-slate-900 tracking-tight">
          About MediSafe AI
        </h1>
        <p className="text-sm sm:text-base text-slate-600 mt-2 leading-relaxed">
          An AI-powered clinical decision-support copilot engineered to prevent adverse drug-drug interactions and medication errors.
        </p>
      </div>

      <DisclaimerBanner />

      {/* Core Safety Invariants */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <h2 className="text-base font-bold text-slate-900 flex items-center space-x-2">
          <Lock className="w-4 h-4 text-emerald-600" />
          <span>Non-Negotiable Clinical Safety Invariants</span>
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div className="p-3.5 rounded-lg border border-slate-200 bg-slate-50/70 space-y-1">
            <span className="font-bold text-slate-900 block">1. Assistive Decision Support Only</span>
            <p className="text-slate-600 leading-relaxed">
              MediSafe AI is strictly a decision-support copilot. It never diagnoses conditions, prescribes pharmaceuticals, alters dosages, or recommends specific therapy plans.
            </p>
          </div>

          <div className="p-3.5 rounded-lg border border-slate-200 bg-slate-50/70 space-y-1">
            <span className="font-bold text-slate-900 block">2. "No Documented Interaction" ≠ "Safe"</span>
            <p className="text-slate-600 leading-relaxed">
              Absence of a documented interaction in the DailyMed database does not establish clinical safety. All medication decisions mandate independent verification by a licensed clinician.
            </p>
          </div>

          <div className="p-3.5 rounded-lg border border-slate-200 bg-slate-50/70 space-y-1">
            <span className="font-bold text-slate-900 block">3. Strict Normalization Handoff Gate</span>
            <p className="text-slate-600 leading-relaxed">
              Unresolved or ambiguous medication text is blocked from entering the safety engine. The system never silently guesses drug identities or infers dosages from weak evidence.
            </p>
          </div>

          <div className="p-3.5 rounded-lg border border-slate-200 bg-slate-50/70 space-y-1">
            <span className="font-bold text-slate-900 block">4. Local Offline Execution & Data Privacy</span>
            <p className="text-slate-600 leading-relaxed">
              Inference is performed entirely on local CPU architecture using offline ontologies and pre-trained models. No patient data is transmitted to third-party LLMs or external cloud APIs.
            </p>
          </div>
        </div>
      </div>

      {/* Technical Architecture */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <h2 className="text-base font-bold text-slate-900 flex items-center space-x-2">
          <Cpu className="w-4 h-4 text-emerald-600" />
          <span>System Pipeline Hierarchy</span>
        </h2>

        <div className="space-y-3 text-xs text-slate-700">
          <div className="flex items-start space-x-3 p-3 bg-slate-50 rounded-lg border border-slate-200">
            <span className="w-6 h-6 rounded-full bg-emerald-600 text-white font-bold flex items-center justify-center flex-shrink-0 text-2xs">
              P5
            </span>
            <div>
              <span className="font-bold text-slate-900">Phase 5.6: Document Ingestion & Aggregation</span>
              <p className="text-slate-500 mt-0.5 leading-relaxed">
                Accepts manual strings, images, or digital/scanned PDFs. Performs PyMuPDF digital text layer extraction or EasyOCR rendering, identifies candidate tokens, normalizes against 3,346 master catalog entities, checks intra-medication conflicts, and constructs candidate pairs.
              </p>
            </div>
          </div>

          <div className="flex items-start space-x-3 p-3 bg-slate-50 rounded-lg border border-slate-200">
            <span className="w-6 h-6 rounded-full bg-emerald-600 text-white font-bold flex items-center justify-center flex-shrink-0 text-2xs">
              P4
            </span>
            <div>
              <span className="font-bold text-slate-900">Phase 4: Safety Decision Engine</span>
              <p className="text-slate-500 mt-0.5 leading-relaxed">
                Orchestrates DailyMed authoritative known interaction lookup, 23-feature gradient-boosted ML risk inference, deterministic uncertainty classification, duplicate therapy detection, and structured explanation generation.
              </p>
            </div>
          </div>

          <div className="flex items-start space-x-3 p-3 bg-slate-50 rounded-lg border border-slate-200">
            <span className="w-6 h-6 rounded-full bg-emerald-600 text-white font-bold flex items-center justify-center flex-shrink-0 text-2xs">
              P6
            </span>
            <div>
              <span className="font-bold text-slate-900">Phase 6: Integration API & Auditing</span>
              <p className="text-slate-500 mt-0.5 leading-relaxed">
                Production-structured FastAPI service with safe CORS, UUID4 request tracing, 15MB upload guards, magic byte validation, and append-only tamper-evident audit logging.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
