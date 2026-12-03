import React from "react";
import { AlertTriangle, AlertCircle, HelpCircle, CheckCircle2, ShieldAlert } from "lucide-react";
import { DecisionStatus } from "../types/api";

interface StatusBadgeProps {
  status: DecisionStatus | "READY_FOR_SAFETY_ANALYSIS" | "EMPTY";
  size?: "sm" | "md" | "lg";
  showDescription?: boolean;
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({
  status,
  size = "md",
  showDescription = false
}) => {
  const getStatusConfig = () => {
    switch (status) {
      case "CRITICAL":
        return {
          label: "CRITICAL",
          sublabel: "Immediate professional review required",
          icon: ShieldAlert,
          bg: "bg-rose-50",
          border: "border-rose-300",
          text: "text-rose-800",
          iconColor: "text-rose-600"
        };
      case "ADVISORY":
        return {
          label: "ADVISORY",
          sublabel: "Potential safety concern identified; review required",
          icon: AlertTriangle,
          bg: "bg-amber-50",
          border: "border-amber-300",
          text: "text-amber-800",
          iconColor: "text-amber-600"
        };
      case "REVIEW":
        return {
          label: "REVIEW",
          sublabel: "Medication identity or evidence requires verification",
          icon: HelpCircle,
          bg: "bg-purple-50",
          border: "border-purple-300",
          text: "text-purple-800",
          iconColor: "text-purple-600"
        };
      case "REVIEW_REQUIRED":
        return {
          label: "REVIEW REQUIRED",
          sublabel: "Prescription requires verification before safety engine evaluation",
          icon: AlertCircle,
          bg: "bg-purple-50",
          border: "border-purple-300",
          text: "text-purple-800",
          iconColor: "text-purple-600"
        };
      case "NO_DOCUMENTED_INTERACTION":
        return {
          label: "NO DOCUMENTED INTERACTION",
          sublabel: "No documented interaction found in evidence dataset. Does not guarantee safety.",
          icon: CheckCircle2,
          bg: "bg-sky-50",
          border: "border-sky-300",
          text: "text-sky-800",
          iconColor: "text-sky-600"
        };
      case "READY_FOR_SAFETY_ANALYSIS":
        return {
          label: "READY FOR ANALYSIS",
          sublabel: "All medication candidates resolved to canonical identities",
          icon: CheckCircle2,
          bg: "bg-emerald-50",
          border: "border-emerald-300",
          text: "text-emerald-800",
          iconColor: "text-emerald-600"
        };
      case "EMPTY":
      default:
        return {
          label: "EMPTY REGIMEN",
          sublabel: "No medication candidates provided or detected",
          icon: HelpCircle,
          bg: "bg-slate-100",
          border: "border-slate-300",
          text: "text-slate-700",
          iconColor: "text-slate-500"
        };
    }
  };

  const config = getStatusConfig();
  const Icon = config.icon;

  const sizeClasses = {
    sm: "px-2 py-0.5 text-xs space-x-1",
    md: "px-2.5 py-1 text-xs sm:text-sm space-x-1.5",
    lg: "px-3.5 py-1.5 text-sm sm:text-base space-x-2 font-semibold"
  };

  const iconSizes = {
    sm: "w-3.5 h-3.5",
    md: "w-4 h-4",
    lg: "w-5 h-5"
  };

  return (
    <div className="inline-flex flex-col">
      <span
        role="status"
        aria-label={`${config.label}: ${config.sublabel}`}
        className={`inline-flex items-center font-bold tracking-wide rounded-md border ${config.bg} ${config.border} ${config.text} ${sizeClasses[size]} shadow-sm`}
      >
        <Icon className={`${iconSizes[size]} ${config.iconColor} flex-shrink-0`} aria-hidden="true" />
        <span>{config.label}</span>
      </span>
      {showDescription && (
        <span className="text-xs text-slate-700 mt-1 max-w-md leading-relaxed">
          {config.sublabel}
        </span>
      )}
    </div>
  );
};
