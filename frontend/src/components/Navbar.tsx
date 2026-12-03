import React, { useState } from "react";
import { Shield, Activity, FileText, History, HelpCircle, AlertTriangle, User as UserIcon, LogIn, LogOut, Key, Check } from "lucide-react";
import { UserProfile } from "../types/api";
import { api } from "../services/api";

interface NavbarProps {
  currentTab: string;
  onSelectTab: (tab: string) => void;
  backendOnline: boolean | null;
  reviewCount?: number;
  currentUser?: UserProfile | null;
  onLogin?: (user: UserProfile) => void;
  onLogout?: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  currentTab,
  onSelectTab,
  backendOnline,
  reviewCount = 0,
  currentUser = null,
  onLogin,
  onLogout
}) => {
  const [showLoginModal, setShowLoginModal] = useState<boolean>(false);
  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [loginError, setLoginError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);

  const navItems = [
    { id: "dashboard", label: "Dashboard", icon: Activity },
    { id: "analyze", label: "Analyze Regimen", icon: Shield },
    { id: "results", label: "Current Results", icon: FileText },
    { id: "review", label: "Review Queue", icon: AlertTriangle, badge: reviewCount },
    { id: "history", label: "History & Audit", icon: History },
    { id: "about", label: "About & Safety", icon: HelpCircle }
  ];

  const handleQuickLogin = async (role: "CLINICIAN" | "REVIEWER" | "ADMIN") => {
    setIsSubmitting(true);
    setLoginError(null);
    const demoEmail = `${role.toLowerCase()}@hospital.org`;
    const demoPassword = "ClinicalPassword2026!";
    try {
      // Attempt login first
      try {
        const resp = await api.login(demoEmail, demoPassword);
        if (onLogin) onLogin(resp.user);
        setShowLoginModal(false);
      } catch {
        // If user does not exist, register them automatically
        await api.register(demoEmail, demoPassword, role);
        const resp = await api.login(demoEmail, demoPassword);
        if (onLogin) onLogin(resp.user);
        setShowLoginModal(false);
      }
    } catch (err: any) {
      setLoginError(err.message || "Failed to authenticate.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCustomLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email || !password) return;
    setIsSubmitting(true);
    setLoginError(null);
    try {
      const resp = await api.login(email, password);
      if (onLogin) onLogin(resp.user);
      setShowLoginModal(false);
      setEmail("");
      setPassword("");
    } catch (err: any) {
      setLoginError(err.message || "Invalid credentials.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <header className="sticky top-0 z-40 bg-white border-b border-slate-200 shadow-sm" role="banner">
      <div className="max-w-7xl 2xl:max-w-[1500px] mx-auto px-4 sm:px-6 lg:px-8 2xl:px-12">
        <div className="flex items-center justify-between h-16 sm:h-20">
          {/* Logo & Clinical Brand */}
          <div
            className="flex items-center space-x-3.5 cursor-pointer select-none"
            onClick={() => onSelectTab("dashboard")}
            role="button"
            aria-label="MediSafe AI Home"
          >
            <div className="w-10 h-10 sm:w-12 sm:h-12 rounded-xl bg-emerald-600 flex items-center justify-center text-white shadow-md shadow-emerald-100 flex-shrink-0">
              <Shield className="w-6 h-6 sm:w-7 sm:h-7 stroke-[2.2]" />
            </div>
            <div>
              <span className="text-xl sm:text-2xl font-black tracking-tight text-slate-900">
                MediSafe <span className="text-emerald-600">AI</span>
              </span>
              <span className="hidden sm:block text-xs font-semibold text-slate-600 tracking-wider uppercase">
                Medication Safety Decision Support
              </span>
            </div>
          </div>

          {/* Desktop Navigation */}
          <nav className="hidden md:flex items-center space-x-1.5" aria-label="Main Navigation">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = currentTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => onSelectTab(item.id)}
                  className={`flex items-center space-x-2 px-3.5 lg:px-4 py-2 sm:py-2.5 rounded-lg text-sm lg:text-base font-semibold transition-smooth ${
                    isActive
                      ? "bg-slate-100 text-emerald-800 shadow-inner"
                      : "text-slate-700 hover:text-slate-900 hover:bg-slate-50"
                  }`}
                  aria-current={isActive ? "page" : undefined}
                >
                  <Icon className={`w-4 h-4 sm:w-5 sm:h-5 ${isActive ? "text-emerald-700" : "text-slate-600"}`} />
                  <span>{item.label}</span>
                  {item.badge !== undefined && item.badge > 0 && (
                    <span className="ml-1.5 px-2 py-0.5 text-xs font-bold rounded-full bg-purple-100 text-purple-800 border border-purple-200">
                      {item.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>

          {/* Right Action Bar (Auth & Backend Status) */}
          <div className="flex items-center space-x-3">
            {/* User Profile / Login Button */}
            {currentUser ? (
              <div className="flex items-center space-x-2">
                <div className="hidden sm:flex flex-col text-right">
                  <span className="text-xs font-bold text-slate-900 truncate max-w-[140px]">{currentUser.email}</span>
                  <span className="text-2xs font-bold text-emerald-700 uppercase tracking-wider">{currentUser.role}</span>
                </div>
                <button
                  onClick={onLogout}
                  title="Sign Out"
                  className="p-2 rounded-xl border border-slate-200 text-slate-600 hover:text-rose-600 hover:bg-rose-50 transition"
                >
                  <LogOut className="w-4 h-4" />
                </button>
              </div>
            ) : (
              <button
                onClick={() => setShowLoginModal(true)}
                className="inline-flex items-center space-x-1.5 px-3 py-1.5 sm:px-3.5 sm:py-2 rounded-xl border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-900 text-xs sm:text-sm font-bold transition shadow-sm"
              >
                <LogIn className="w-4 h-4 text-emerald-700" />
                <span>Sign In</span>
              </button>
            )}

            {/* Backend Status Pill */}
            <div
              className={`flex items-center space-x-2 px-3 sm:px-3.5 py-1.5 sm:py-2 rounded-full text-xs sm:text-sm font-semibold border ${
                backendOnline === true
                  ? "bg-emerald-50 text-emerald-800 border-emerald-300"
                  : backendOnline === false
                  ? "bg-rose-50 text-rose-800 border-rose-300"
                  : "bg-slate-50 text-slate-600 border-slate-200"
              }`}
              title={
                backendOnline === true
                  ? "Phase 8 PostgreSQL & Safety Pipeline Operational"
                  : "Backend Unreachable"
              }
            >
              <span
                className={`w-2.5 h-2.5 rounded-full ${
                  backendOnline === true
                    ? "bg-emerald-500 animate-pulse"
                    : backendOnline === false
                    ? "bg-rose-500"
                    : "bg-slate-400"
                }`}
              />
              <span className="hidden sm:inline">
                {backendOnline === true
                  ? "Backend Connected (v8.0.0)"
                  : backendOnline === false
                  ? "Backend Offline"
                  : "Checking..."}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Login Modal */}
      {showLoginModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-md w-full p-6 sm:p-8 shadow-2xl border border-slate-200 space-y-5 animate-in fade-in zoom-in-95 duration-200">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center space-x-2">
                <Key className="w-5 h-5 text-emerald-600" />
                <h3 className="text-lg font-bold text-slate-900">Clinical User Authentication</h3>
              </div>
              <button
                onClick={() => setShowLoginModal(false)}
                className="text-slate-400 hover:text-slate-600 text-sm font-bold"
              >
                ✕
              </button>
            </div>

            {loginError && (
              <div className="p-3.5 bg-rose-50 border border-rose-200 text-rose-800 rounded-xl text-xs">
                {loginError}
              </div>
            )}

            {/* Quick 1-Click Role Logins for testing */}
            <div className="space-y-2">
              <label className="text-xs font-bold text-slate-700 uppercase tracking-wider block">
                Quick-Select Test Clinical Role:
              </label>
              <div className="grid grid-cols-3 gap-2">
                <button
                  type="button"
                  onClick={() => handleQuickLogin("CLINICIAN")}
                  disabled={isSubmitting}
                  className="p-2.5 rounded-xl border border-slate-200 hover:border-emerald-500 hover:bg-emerald-50 text-left transition"
                >
                  <span className="block text-xs font-bold text-slate-900">Clinician</span>
                  <span className="text-2xs text-slate-500 block">Analyze Regimens</span>
                </button>
                <button
                  type="button"
                  onClick={() => handleQuickLogin("REVIEWER")}
                  disabled={isSubmitting}
                  className="p-2.5 rounded-xl border border-slate-200 hover:border-purple-500 hover:bg-purple-50 text-left transition"
                >
                  <span className="block text-xs font-bold text-slate-900">Reviewer</span>
                  <span className="text-2xs text-slate-500 block">Action Queue</span>
                </button>
                <button
                  type="button"
                  onClick={() => handleQuickLogin("ADMIN")}
                  disabled={isSubmitting}
                  className="p-2.5 rounded-xl border border-slate-200 hover:border-blue-500 hover:bg-blue-50 text-left transition"
                >
                  <span className="block text-xs font-bold text-slate-900">Admin</span>
                  <span className="text-2xs text-slate-500 block">Manage Users</span>
                </button>
              </div>
            </div>

            <div className="relative flex py-1 items-center">
              <div className="flex-grow border-t border-slate-200"></div>
              <span className="flex-shrink mx-3 text-2xs text-slate-400 uppercase font-bold">Or enter credentials</span>
              <div className="flex-grow border-t border-slate-200"></div>
            </div>

            <form onSubmit={handleCustomLogin} className="space-y-3">
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">Email Address</label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="doctor@hospital.org"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">Password</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••••••"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>
              <button
                type="submit"
                disabled={isSubmitting || !email || !password}
                className="w-full py-3 rounded-xl bg-slate-900 hover:bg-emerald-600 text-white font-bold text-sm transition shadow-md disabled:opacity-50"
              >
                {isSubmitting ? "Authenticating..." : "Sign In with Credentials"}
              </button>
            </form>
          </div>
        </div>
      )}
    </header>
  );
};
