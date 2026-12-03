import React from "react";
import { AlertCircle } from "lucide-react";

interface DisclaimerBannerProps {
  compact?: boolean;
}

export const DisclaimerBanner: React.FC<DisclaimerBannerProps> = ({ compact = false }) => {
  return (
    <div
      role="note"
      aria-label="Clinical Regulatory Disclaimer"
      className={`rounded-2xl border border-amber-300 bg-amber-50/95 text-amber-950 ${
        compact ? "p-3.5 text-xs" : "p-5 sm:p-6 text-sm sm:text-base"
      } shadow-sm`}
    >
      <div className="flex items-start space-x-3.5">
        <AlertCircle className={`flex-shrink-0 text-amber-800 ${compact ? "w-4 h-4 mt-0.5" : "w-6 h-6 mt-0.5"}`} />
        <div className="leading-relaxed">
          <span className="font-bold text-amber-950">Clinical Decision Support Disclaimer: </span>
          <span>
            MediSafe AI is an assistive decision-support copilot designed to support qualified clinicians.
            It does NOT provide medical diagnoses, treatment plans, or autonomous prescribing.
            A result indicating no documented interaction does NOT establish clinical safety. All medication decisions mandate professional review by a licensed healthcare professional.
          </span>
        </div>
      </div>
    </div>
  );
};
