import React, { useEffect, useState } from "react";
import { Loader2, FileSearch, Database, ShieldAlert, Check } from "lucide-react";

interface ProcessingOverlayProps {
  inputType: "manual" | "document";
}

const STAGES = [
  { label: "Reading prescription source input", icon: FileSearch },
  { label: "Extracting medication candidate entities", icon: Loader2 },
  { label: "Normalizing candidates against master drug ontology", icon: Database },
  { label: "Evaluating DailyMed evidence & ML interaction risk", icon: ShieldAlert },
  { label: "Compiling auditable clinical safety response", icon: Check }
];

export const ProcessingOverlay: React.FC<ProcessingOverlayProps> = ({ inputType }) => {
  const [currentStage, setCurrentStage] = useState<number>(0);

  useEffect(() => {
    // Advance progress stages smoothly across realistic time window
    const intervals = [600, 1200, 1800, 2400];
    const timers = intervals.map((delay, index) =>
      setTimeout(() => {
        setCurrentStage(index + 1);
      }, delay)
    );

    return () => {
      timers.forEach(clearTimeout);
    };
  }, []);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Analysis in progress"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4"
    >
      <div className="bg-white rounded-xl shadow-2xl border border-slate-200 max-w-md w-full p-6 text-center">
        <div className="w-14 h-14 bg-emerald-100 text-emerald-700 rounded-full flex items-center justify-center mx-auto mb-4">
          <Loader2 className="w-8 h-8 animate-spin" />
        </div>

        <h3 className="text-lg font-bold text-slate-900 mb-1">
          Processing {inputType === "document" ? "Prescription Document" : "Medication Regimen"}
        </h3>
        <p className="text-xs text-slate-500 mb-6">
          Executing Phase 5.6 Ingestion and Phase 4 Clinical Safety Engine...
        </p>

        {/* Multi-stage Progress Indicators */}
        <div className="space-y-3 text-left">
          {STAGES.map((stage, idx) => {
            const isCompleted = currentStage > idx;
            const isCurrent = currentStage === idx;
            const Icon = stage.icon;

            return (
              <div
                key={idx}
                className={`flex items-center space-x-3 p-2.5 rounded-lg border text-xs font-medium transition-smooth ${
                  isCompleted
                    ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                    : isCurrent
                    ? "bg-blue-50 border-blue-200 text-blue-800 ring-1 ring-blue-400"
                    : "bg-slate-50 border-slate-200 text-slate-400"
                }`}
              >
                <div
                  className={`w-6 h-6 rounded-full flex items-center justify-center flex-shrink-0 ${
                    isCompleted
                      ? "bg-emerald-600 text-white"
                      : isCurrent
                      ? "bg-blue-600 text-white animate-pulse"
                      : "bg-slate-200 text-slate-500"
                  }`}
                >
                  {isCompleted ? <Check className="w-3.5 h-3.5" /> : <Icon className="w-3.5 h-3.5" />}
                </div>
                <span className="truncate">{stage.label}</span>
              </div>
            );
          })}
        </div>

        <div className="mt-6 text-2xs text-slate-400">
          Pure CPU pipeline • Master catalog resolution • Zero external AI API calls
        </div>
      </div>
    </div>
  );
};
