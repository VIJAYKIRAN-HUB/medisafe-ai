import React, { useState } from "react";
import { Plus, Trash2, Upload, FileText, AlertCircle, ArrowRight, ShieldCheck, Check } from "lucide-react";
import { DisclaimerBanner } from "../components/DisclaimerBanner";
import { ProcessingOverlay } from "../components/ProcessingOverlay";
import { api } from "../services/api";
import { AnalyzeResponse } from "../types/api";

interface AnalyzeProps {
  onAnalysisComplete: (response: AnalyzeResponse, inputType: "manual" | "document") => void;
}

const SUPPORTED_EXTENSIONS = [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".pdf"];
const MAX_SIZE_MB = 15;

export const Analyze: React.FC<AnalyzeProps> = ({ onAnalysisComplete }) => {
  const [activeTab, setActiveTab] = useState<"manual" | "upload">("manual");
  const [medications, setMedications] = useState<string[]>([
    "Warfarin 5 mg once daily",
    "Amiodarone 200 mg once daily"
  ]);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isProcessing, setIsProcessing] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Manual list handlers
  const handleAddMedication = () => {
    setMedications([...medications, ""]);
  };

  const handleUpdateMedication = (index: number, val: string) => {
    const updated = [...medications];
    updated[index] = val;
    setMedications(updated);
  };

  const handleRemoveMedication = (index: number) => {
    if (medications.length <= 1) return;
    setMedications(medications.filter((_, i) => i !== index));
  };

  const handleLoadSample = (sampleType: "critical" | "clear" | "ambiguous" | "conflict") => {
    setErrorMessage(null);
    if (sampleType === "critical") {
      setMedications(["Warfarin 5 mg once daily", "Amiodarone 200 mg once daily"]);
    } else if (sampleType === "clear") {
      setMedications(["fenofibric acid 134 mg", "urokinase 250000 IU"]);
    } else if (sampleType === "ambiguous") {
      setMedications(["Warfarin 5 mg", "acunistat 1 tab"]);
    } else if (sampleType === "conflict") {
      setMedications(["Warfarin 5 mg", "Warfarin 2 mg"]);
    }
  };

  // File upload handlers
  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setErrorMessage(null);
    const files = e.target.files;
    if (!files || files.length === 0) return;

    const file = files[0];
    const ext = "." + file.name.split(".").pop()?.toLowerCase();

    if (!SUPPORTED_EXTENSIONS.includes(ext)) {
      setErrorMessage(`Unsupported format '${ext}'. Allowed: PNG, JPG, WEBP, BMP, TIFF, PDF.`);
      setSelectedFile(null);
      return;
    }

    if (file.size > MAX_SIZE_MB * 1024 * 1024) {
      setErrorMessage(`File exceeds ${MAX_SIZE_MB}MB maximum limit.`);
      setSelectedFile(null);
      return;
    }

    setSelectedFile(file);
  };

  const handleRemoveFile = () => {
    setSelectedFile(null);
    setErrorMessage(null);
  };

  // Submit handler
  const handleRunAnalysis = async () => {
    setErrorMessage(null);

    if (activeTab === "manual") {
      const filtered = medications.map((m) => m.trim()).filter((m) => m.length > 0);
      if (filtered.length === 0) {
        setErrorMessage("Please enter at least one medication before analyzing.");
        return;
      }

      setIsProcessing(true);
      try {
        const response = await api.analyzeManual(filtered);
        onAnalysisComplete(response, "manual");
      } catch (err: any) {
        setErrorMessage(err.message || "An unexpected error occurred during analysis.");
      } finally {
        setIsProcessing(false);
      }
    } else {
      if (!selectedFile) {
        setErrorMessage("Please select a prescription image or PDF file before analyzing.");
        return;
      }

      setIsProcessing(true);
      try {
        const response = await api.analyzeFile(selectedFile);
        onAnalysisComplete(response, "document");
      } catch (err: any) {
        setErrorMessage(err.message || "An unexpected error occurred during document processing.");
      } finally {
        setIsProcessing(false);
      }
    }
  };

  return (
    <div className="max-w-5xl 2xl:max-w-6xl mx-auto space-y-8">
      {/* Title */}
      <div>
        <h1 className="text-2xl sm:text-3xl lg:text-4xl font-black text-slate-900 tracking-tight">
          Medication Regimen Safety Analysis
        </h1>
        <p className="text-sm sm:text-base text-slate-600 mt-2 leading-relaxed">
          Input raw prescription strings or upload document images and multi-page PDFs for automated extraction, catalog normalization, and interaction risk evaluation.
        </p>
      </div>

      <DisclaimerBanner />

      {/* Tabs */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="flex border-b border-slate-200">
          <button
            onClick={() => {
              setActiveTab("manual");
              setErrorMessage(null);
            }}
            className={`flex-1 py-4 sm:py-5 px-6 text-sm sm:text-base font-bold text-center transition-smooth border-b-2 ${
              activeTab === "manual"
                ? "border-emerald-600 text-emerald-800 bg-emerald-50/50"
                : "border-transparent text-slate-600 hover:text-slate-900 hover:bg-slate-50"
            }`}
          >
            Tab 1: Manual Medication List
          </button>
          <button
            onClick={() => {
              setActiveTab("upload");
              setErrorMessage(null);
            }}
            className={`flex-1 py-4 sm:py-5 px-6 text-sm sm:text-base font-bold text-center transition-smooth border-b-2 ${
              activeTab === "upload"
                ? "border-emerald-600 text-emerald-800 bg-emerald-50/50"
                : "border-transparent text-slate-600 hover:text-slate-900 hover:bg-slate-50"
            }`}
          >
            Tab 2: Upload Prescription Document
          </button>
        </div>

        <div className="p-6 sm:p-8 space-y-6">
          {/* TAB 1: MANUAL ENTRY */}
          {activeTab === "manual" && (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <label className="text-xs sm:text-sm font-bold text-slate-800 uppercase tracking-wider">
                  Medications & Dosages ({medications.length})
                </label>
                {/* Clinical Test Regimens Picker */}
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="text-slate-500 font-medium">Quick Scenarios:</span>
                  <button
                    onClick={() => handleLoadSample("critical")}
                    className="px-3 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-800 font-semibold transition"
                  >
                    Known Interaction
                  </button>
                  <button
                    onClick={() => handleLoadSample("clear")}
                    className="px-3 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-800 font-semibold transition"
                  >
                    No Documented Interaction
                  </button>
                  <button
                    onClick={() => handleLoadSample("ambiguous")}
                    className="px-3 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-800 font-semibold transition"
                  >
                    Ambiguous
                  </button>
                  <button
                    onClick={() => handleLoadSample("conflict")}
                    className="px-3 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-800 font-semibold transition"
                  >
                    Conflict
                  </button>
                </div>
              </div>

              <div className="space-y-3">
                {medications.map((med, idx) => (
                  <div key={idx} className="flex items-center space-x-3">
                    <span className="text-sm font-mono font-bold text-slate-400 w-7 text-right">
                      {idx + 1}.
                    </span>
                    <input
                      type="text"
                      value={med}
                      onChange={(e) => handleUpdateMedication(idx, e.target.value)}
                      placeholder="e.g. Warfarin 5 mg once daily or Metformin 500 mg"
                      className="flex-1 px-4 py-3 sm:py-3.5 text-sm sm:text-base rounded-xl border border-slate-300 focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 text-slate-900 bg-white shadow-sm"
                      disabled={isProcessing}
                    />
                    <button
                      type="button"
                      onClick={() => handleRemoveMedication(idx)}
                      disabled={medications.length <= 1 || isProcessing}
                      className="p-3 text-slate-400 hover:text-rose-600 disabled:opacity-30 disabled:hover:text-slate-400 transition rounded-lg hover:bg-slate-100"
                      aria-label={`Remove row ${idx + 1}`}
                    >
                      <Trash2 className="w-5 h-5" />
                    </button>
                  </div>
                ))}
              </div>

              <div className="pt-2 flex justify-start">
                <button
                  type="button"
                  onClick={handleAddMedication}
                  disabled={isProcessing}
                  className="inline-flex items-center space-x-2 px-4 py-2.5 rounded-xl text-xs sm:text-sm font-bold text-emerald-800 bg-emerald-50 hover:bg-emerald-100 border border-emerald-300 transition shadow-sm"
                >
                  <Plus className="w-4 h-4" />
                  <span>Add Another Medication</span>
                </button>
              </div>
            </div>
          )}

          {/* TAB 2: DOCUMENT UPLOAD */}
          {activeTab === "upload" && (
            <div className="space-y-5">
              <label className="text-xs sm:text-sm font-bold text-slate-800 uppercase tracking-wider block">
                Prescription Image or Multi-Page PDF Document
              </label>

              {!selectedFile ? (
                <div className="border-2 border-dashed border-slate-300 rounded-2xl p-10 sm:p-14 text-center hover:border-emerald-500 bg-slate-50/60 transition-smooth relative cursor-pointer">
                  <Upload className="w-12 h-12 text-slate-400 mx-auto mb-4" />
                  <p className="text-base sm:text-lg font-bold text-slate-900">
                    Click to browse or drag & drop prescription file
                  </p>
                  <p className="text-xs sm:text-sm text-slate-600 mt-2">
                    Supports PNG, JPG, JPEG, WEBP, BMP, TIFF, and multi-page PDF (up to 15 MB)
                  </p>
                  <input
                    type="file"
                    accept=".png,.jpg,.jpeg,.webp,.bmp,.tiff,.tif,.pdf"
                    onChange={handleFileChange}
                    className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
                    disabled={isProcessing}
                    aria-label="Upload prescription file"
                  />
                </div>
              ) : (
                <div className="bg-slate-50 border border-slate-200 rounded-2xl p-5 flex items-center justify-between">
                  <div className="flex items-center space-x-4">
                    <div className="w-12 h-12 rounded-xl bg-emerald-100 text-emerald-800 flex items-center justify-center font-bold text-sm uppercase">
                      {selectedFile.name.split(".").pop()}
                    </div>
                    <div>
                      <h4 className="text-base font-bold text-slate-900 truncate max-w-md">
                        {selectedFile.name}
                      </h4>
                      <p className="text-xs sm:text-sm text-slate-600 mt-0.5">
                        {(selectedFile.size / 1024).toFixed(1)} KB • {selectedFile.type || "Document"}
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={handleRemoveFile}
                    className="text-sm text-rose-600 hover:text-rose-800 font-bold px-3 py-1.5 rounded-lg hover:bg-rose-50 transition"
                    disabled={isProcessing}
                  >
                    Remove
                  </button>
                </div>
              )}

              <div className="text-xs text-slate-600 leading-relaxed bg-slate-50 p-4 rounded-xl border border-slate-200">
                <span className="font-bold text-slate-800">Privacy Notice: </span>
                Uploaded documents are temporarily parsed in-memory on the local server CPU and deleted immediately after processing. Zero patient data is permanently retained.
              </div>
            </div>
          )}

          {/* Error Message */}
          {errorMessage && (
            <div className="p-4 bg-rose-50 border border-rose-200 text-rose-800 rounded-xl text-sm flex items-start space-x-3">
              <AlertCircle className="w-5 h-5 text-rose-600 flex-shrink-0 mt-0.5" />
              <div>
                <span className="font-bold">Error: </span>
                <span>{errorMessage}</span>
              </div>
            </div>
          )}

          {/* Submit Action */}
          <div className="pt-5 border-t border-slate-100 flex justify-end">
            <button
              onClick={handleRunAnalysis}
              disabled={isProcessing}
              className="inline-flex items-center space-x-2.5 px-8 py-4 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-base shadow-lg shadow-emerald-200 transition-smooth disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <span>Execute Safety Analysis</span>
              <ArrowRight className="w-5 h-5" />
            </button>
          </div>
        </div>
      </div>

      {isProcessing && <ProcessingOverlay inputType={activeTab === "manual" ? "manual" : "document"} />}
    </div>
  );
};
