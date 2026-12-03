import React, { useState, useEffect } from "react";
import { Navbar } from "./components/Navbar";
import { Dashboard } from "./pages/Dashboard";
import { Analyze } from "./pages/Analyze";
import { Results } from "./pages/Results";
import { ReviewPage } from "./pages/ReviewPage";
import { HistoryPage } from "./pages/HistoryPage";
import { AboutPage } from "./pages/AboutPage";
import { api } from "./services/api";
import { AnalyzeResponse, SessionHistoryItem, UserProfile } from "./types/api";

export const App: React.FC = () => {
  const [currentTab, setCurrentTab] = useState<string>("dashboard");
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);
  const [currentResult, setCurrentResult] = useState<AnalyzeResponse | null>(null);
  const [sessionHistory, setSessionHistory] = useState<SessionHistoryItem[]>([]);
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null);

  // Check health and current auth user on startup
  useEffect(() => {
    const probeHealth = async () => {
      try {
        const h = await api.checkHealth();
        setBackendOnline(h.status === "ok");
      } catch {
        setBackendOnline(false);
      }
    };
    probeHealth();

    const checkAuth = async () => {
      if (api.getAuthToken()) {
        try {
          const me = await api.getMe();
          setCurrentUser(me);
        } catch {
          api.logout();
          setCurrentUser(null);
        }
      }
    };
    checkAuth();

    // Periodic heartbeat every 30s
    const timer = setInterval(probeHealth, 30000);
    return () => clearInterval(timer);
  }, []);

  const handleAnalysisComplete = (
    response: AnalyzeResponse,
    inputType: "manual" | "document"
  ) => {
    setCurrentResult(response);

    const historyItem: SessionHistoryItem = {
      id: response.request_id,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
      inputType,
      medicationCount: response.canonical_medications.length,
      overallStatus: (response.overall_status || response.status) as any,
      findingsCount: response.pair_findings.length,
      auditId: response.audit_identifier,
      response
    };

    setSessionHistory((prev) => [historyItem, ...prev]);
    setCurrentTab("results");
  };

  const handleSelectHistoryItem = (item: SessionHistoryItem) => {
    setCurrentResult(item.response);
    setCurrentTab("results");
  };

  const handleSelectAnalysisResponse = (resp: AnalyzeResponse) => {
    setCurrentResult(resp);
    setCurrentTab("results");
  };

  const handleInspectAudit = (auditId: string) => {
    setCurrentTab("history");
  };

  const handleLogin = (user: UserProfile) => {
    setCurrentUser(user);
  };

  const handleLogout = () => {
    api.logout();
    setCurrentUser(null);
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      {/* Top Navigation */}
      <Navbar
        currentTab={currentTab}
        onSelectTab={setCurrentTab}
        backendOnline={backendOnline}
        reviewCount={currentResult?.review_items?.length || 0}
        currentUser={currentUser}
        onLogin={handleLogin}
        onLogout={handleLogout}
      />

      {/* Main Container */}
      <main className="flex-1 max-w-7xl 2xl:max-w-[1500px] w-full mx-auto px-4 sm:px-6 lg:px-8 2xl:px-12 py-8 lg:py-10">
        {currentTab === "dashboard" && (
          <Dashboard
            onNavigate={setCurrentTab}
            sessionHistory={sessionHistory}
            backendOnline={backendOnline}
          />
        )}

        {currentTab === "analyze" && (
          <Analyze onAnalysisComplete={handleAnalysisComplete} />
        )}

        {currentTab === "results" && (
          <Results
            result={currentResult}
            onNewAnalysis={() => setCurrentTab("analyze")}
            onInspectAudit={handleInspectAudit}
          />
        )}

        {currentTab === "review" && (
          <ReviewPage
            currentResult={currentResult}
            onNavigate={setCurrentTab}
          />
        )}

        {currentTab === "history" && (
          <HistoryPage
            sessionHistory={sessionHistory}
            onSelectHistoryItem={handleSelectHistoryItem}
            onSelectAnalysisResponse={handleSelectAnalysisResponse}
          />
        )}

        {currentTab === "about" && <AboutPage />}
      </main>

      {/* Clinical Footer */}
      <footer className="border-t border-slate-200 bg-white py-6 mt-12">
        <div className="max-w-7xl 2xl:max-w-[1500px] mx-auto px-4 sm:px-6 lg:px-8 2xl:px-12 flex flex-col sm:flex-row items-center justify-between text-xs sm:text-sm text-slate-600 gap-3">
          <div className="font-semibold text-slate-800">
            MediSafe AI v8.0.0 • Clinical Decision Support Copilot
          </div>
          <div className="text-xs text-slate-500 text-center sm:text-right">
            Phase 4 Clinical Safety Engine • Phase 5.6 Ingestion • Phase 8 Persistence • All therapy decisions mandate licensed clinician review.
          </div>
        </div>
      </footer>
    </div>
  );
};

export default App;
