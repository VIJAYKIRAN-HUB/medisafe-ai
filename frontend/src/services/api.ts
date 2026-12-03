/**
 * MediSafe AI — Centralized API Client
 * File: frontend/src/services/api.ts
 *
 * Handles HTTP requests to the FastAPI backend with:
 * - JWT authentication token management
 * - Persistent history and review queue integration
 * - Robust error mapping and timeout handling
 */

import {
  HealthResponse,
  AnalyzeManualRequest,
  AnalyzeResponse,
  AuditRecord,
  ErrorResponse,
  TokenResponse,
  UserProfile,
  ReviewItemDetail,
  AnalysisListResponse
} from "../types/api";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000";

const DEFAULT_TIMEOUT_MS = 60000; // 60s timeout for CPU OCR if needed

class ApiClient {
  private baseUrl: string;
  private token: string | null = null;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
    // Load persisted token if available in sessionStorage
    try {
      this.token = sessionStorage.getItem("medisafe_auth_token");
    } catch {
      this.token = null;
    }
  }

  public setAuthToken(token: string | null) {
    this.token = token;
    try {
      if (token) {
        sessionStorage.setItem("medisafe_auth_token", token);
      } else {
        sessionStorage.removeItem("medisafe_auth_token");
      }
    } catch {}
  }

  public getAuthToken(): string | null {
    return this.token;
  }

  private async fetchWithTimeout(
    url: string,
    options: RequestInit,
    timeoutMs: number = DEFAULT_TIMEOUT_MS
  ): Promise<Response> {
    const controller = new AbortController();
    const id = setTimeout(() => controller.abort(), timeoutMs);

    // Merge auth header if available
    const headers = new Headers(options.headers || {});
    if (this.token && !headers.has("Authorization")) {
      headers.set("Authorization", `Bearer ${this.token}`);
    }

    try {
      const response = await fetch(url, {
        ...options,
        headers,
        signal: controller.signal
      });
      clearTimeout(id);
      return response;
    } catch (err: any) {
      clearTimeout(id);
      if (err.name === "AbortError") {
        throw new Error("Request timed out. The server took too long to respond.");
      }
      throw new Error(
        "Network connection failed. Please ensure the MediSafe AI backend is running on " +
          this.baseUrl
      );
    }
  }

  private async handleResponse<T>(response: Response): Promise<T> {
    if (!response.ok) {
      let errorMessage = `HTTP Error ${response.status}: ${response.statusText}`;
      try {
        const errorJson: ErrorResponse = await response.json();
        if (errorJson.message) {
          errorMessage = errorJson.message;
        } else if ((errorJson as any).detail) {
          errorMessage = (errorJson as any).detail;
        }
      } catch {
        // Fallback to text status
      }
      throw new Error(errorMessage);
    }
    return response.json() as Promise<T>;
  }

  /** Liveness / Health probe */
  public async checkHealth(): Promise<HealthResponse> {
    const resp = await this.fetchWithTimeout(`${this.baseUrl}/health`, {
      method: "GET"
    }, 5000);
    return this.handleResponse<HealthResponse>(resp);
  }

  /** Authentication Endpoints */
  public async login(email: string, password: string): Promise<TokenResponse> {
    const resp = await this.fetchWithTimeout(`${this.baseUrl}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password })
    });
    const data = await this.handleResponse<TokenResponse>(resp);
    this.setAuthToken(data.access_token);
    return data;
  }

  public async register(email: string, password: string, role: string = "CLINICIAN"): Promise<UserProfile> {
    const resp = await this.fetchWithTimeout(`${this.baseUrl}/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, role })
    });
    return this.handleResponse<UserProfile>(resp);
  }

  public async getMe(): Promise<UserProfile> {
    const resp = await this.fetchWithTimeout(`${this.baseUrl}/auth/me`, {
      method: "GET"
    });
    return this.handleResponse<UserProfile>(resp);
  }

  public logout() {
    this.setAuthToken(null);
  }

  /** Analyze manual medication list */
  public async analyzeManual(
    medications: string[],
    patientContext?: Record<string, any>
  ): Promise<AnalyzeResponse> {
    const payload: AnalyzeManualRequest = {
      input_type: "manual",
      medications,
      patient_context: patientContext
    };

    const resp = await this.fetchWithTimeout(`${this.baseUrl}/analyze`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify(payload)
    });
    return this.handleResponse<AnalyzeResponse>(resp);
  }

  /** Analyze uploaded prescription document (PDF or Image) */
  public async analyzeFile(file: File): Promise<AnalyzeResponse> {
    const formData = new FormData();
    formData.append("file", file);

    const resp = await this.fetchWithTimeout(`${this.baseUrl}/analyze`, {
      method: "POST",
      body: formData
    });
    return this.handleResponse<AnalyzeResponse>(resp);
  }

  /** Persistent Analysis History */
  public async listAnalyses(limit: number = 50, offset: number = 0): Promise<AnalysisListResponse> {
    const resp = await this.fetchWithTimeout(`${this.baseUrl}/analyses?limit=${limit}&offset=${offset}`, {
      method: "GET"
    });
    return this.handleResponse<AnalysisListResponse>(resp);
  }

  public async getAnalysisDetail(analysisId: string): Promise<AnalyzeResponse> {
    const resp = await this.fetchWithTimeout(`${this.baseUrl}/analyses/${analysisId}`, {
      method: "GET"
    });
    return this.handleResponse<AnalyzeResponse>(resp);
  }

  /** Human Review Queue */
  public async listReviewQueue(status?: string): Promise<ReviewItemDetail[]> {
    const url = status ? `${this.baseUrl}/review?review_status=${status}` : `${this.baseUrl}/review`;
    const resp = await this.fetchWithTimeout(url, {
      method: "GET"
    });
    return this.handleResponse<ReviewItemDetail[]>(resp);
  }

  public async getReviewItemDetail(reviewId: string): Promise<ReviewItemDetail> {
    const resp = await this.fetchWithTimeout(`${this.baseUrl}/review/${reviewId}`, {
      method: "GET"
    });
    return this.handleResponse<ReviewItemDetail>(resp);
  }

  public async submitReviewAction(
    reviewId: string,
    action: "CONFIRMED" | "DISMISSED" | "NEEDS_MORE_INFORMATION",
    notes?: string
  ): Promise<ReviewItemDetail> {
    const resp = await this.fetchWithTimeout(`${this.baseUrl}/review/${reviewId}/action`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, notes })
    });
    return this.handleResponse<ReviewItemDetail>(resp);
  }

  /** Retrieve an audit record by ID */
  public async getAuditRecord(auditId: string): Promise<AuditRecord> {
    const resp = await this.fetchWithTimeout(`${this.baseUrl}/audit/${auditId}`, {
      method: "GET"
    });
    return this.handleResponse<AuditRecord>(resp);
  }
}

export const api = new ApiClient(API_BASE_URL);
