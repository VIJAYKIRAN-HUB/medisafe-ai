# MediSafe AI — Google Gemini Real-Time Reasoning Layer Integration Guide

**Document Reference:** `docs/GEMINI_INTEGRATION.md`  
**Integration Status:** Feature Implemented & Production-Hardened  
**Safety Invariant:** Zero modification to Phase 4 (`v4.0.0-baseline`) or Phase 5.6 (`v5.6.0`) Core Logic  

---

## 1. Executive Summary & Pipeline Architecture

The **Google Gemini Real-Time Reasoning Layer** upgrades MediSafe AI into an evidence-assisted, explainable clinical safety copilot. Gemini functions strictly as an **additive multi-agent reasoning, reconciliation, and explainability layer** around the existing deterministic Phase 4 SafetyEngine and Phase 11 Live Evidence components.

```
                    ┌────────────────────────────┐
                    │    INPUT (OCR / Manual)    │
                    └─────────────┬──────────────┘
                                  │
                                  ▼
                    ┌────────────────────────────┐
                    │  Phase 5.6 Ingestion Core  │
                    │ (FROZEN: OCR + Normalizer) │
                    └─────────────┬──────────────┘
                                  │
                                  ▼
                    ┌────────────────────────────┐
                    │     Safety Handoff Gate    │
                    │  (phase4_eligible == True) │
                    └─────────────┬──────────────┘
                                  │
                                  ▼
                    ┌────────────────────────────┐
                    │    Phase 4 SafetyEngine    │
                    │ (FROZEN: 17,042 Census DDI │
                    │ + 23-Feature ML Predictor) │
                    └─────────────┬──────────────┘
                                  │
                                  ▼
                    ┌────────────────────────────┐
                    │  Phase 11 Live Evidence    │
                    │ (RxNorm RxCUIs + openFDA)  │
                    └─────────────┬──────────────┘
                                  │
                                  ▼
                    ┌────────────────────────────┐
                    │  GEMINI REASONING LAYER    │
                    │ - Evidence Synthesis       │
                    │ - Inconsistency Detection  │
                    │ - Agreement Reconciliation │
                    │ - Measured Latency (ms)    │
                    └─────────────┬──────────────┘
                                  │
                                  ▼
                    ┌────────────────────────────┐
                    │ Enriched Results & Audit   │
                    │ (Results.tsx + PostgreSQL) │
                    └────────────────────────────┘
```

---

## 2. Non-Negotiable Clinical Safety Invariants

1. **Deterministic Precedence:** The Phase 4 deterministic safety engine remains the clinical authority. Gemini CANNOT silently overwrite a Phase 4 alert.
2. **Disagreement Transparency:** If Gemini suggests `ADVISORY` while Phase 4 determines `CRITICAL`, the system flags `agreement: false`, displays both assessments side-by-side, and mandates clinician review.
3. **No Autonomous Clinical Actions:** Gemini is strictly forbidden from prescribing, changing dosages, or recommending therapy initiation or termination.
4. **Zero Fabrication:** Gemini receives real normalized drugs, ML probability, local DailyMed census status, and openFDA label excerpts. It is barred from hallucinating citations or clinical evidence.
5. **No Evidence ≠ Safe:** Absence of documented interactions never equals clinical safety. All outputs mandate professional review.
6. **Self-Reported Confidence ≠ Accuracy:** Gemini's self-reported confidence rating (`HIGH`, `MODERATE`, `LOW`) is explicitly labeled as subjective confidence, never called "accuracy".

---

## 3. Quota & Status Telemetry Matrix

Outbound calls to the Google Gemini API are inspected and mapped to granular operational statuses:

| Status Code / Condition | Mapped Enum | UI Badge | System Behavior |
| :--- | :---: | :---: | :--- |
| **HTTP 200 + Valid JSON** | `LIVE` | Emerald | Renders multi-agent consensus, reasoning, and latency |
| **HTTP 429 (Rate Limit)** | `RATE_LIMITED` | Amber | Preserves Phase 4 finding, displays rate limit notice |
| **HTTP 429 (Resource Exhausted)** | `QUOTA_EXCEEDED` | Amber | Preserves Phase 4 finding, displays quota notice |
| **HTTP 401 / 403 (Invalid Key)** | `AUTH_FAILURE` | Rose | Preserves Phase 4 finding, logs authentication error |
| **Timeout (> 5.0 seconds)** | `TIMEOUT` | Amber | Preserves Phase 4 finding, displays timeout notice |
| **HTTP 5xx / Malformed JSON** | `API_UNAVAILABLE` | Slate | Preserves Phase 4 finding, displays fail-safe notice |
| **Empty Key / Disabled** | `DISABLED` | Slate | Silent fallback to Phase 4 + Phase 11 baseline |

---

## 4. API Key Security & Privacy

1. **Backend Only:** `GEMINI_API_KEY` is loaded strictly on the FastAPI backend via environment variables. It is **never** bundled or referenced in React/Vite/frontend code.
2. **Zero Key in URLs:** Authentication uses the `x-goog-api-key` HTTP header, preventing keys from leaking in HTTP proxy logs or browser query strings.
3. **Zero PII:** Prompts contain solely de-identified chemical entities, ML scores, and public SPL text. No patient names, ages, MRNs, or prescription images are sent to Gemini.
4. **Secret Isolation:** Telemetry data structures strictly sanitize and omit API keys and authorization headers.

---

## 5. Configuration Reference

```bash
# Google Gemini API Configuration
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
GEMINI_TIMEOUT_SECONDS=5.0
GEMINI_MAX_RETRIES=2
GEMINI_ENABLED=true
```

### 5.1 Current Model Support & Deprecations (October 2026 Audit)
- **Superseded/Retired:** `gemini-1.5-flash` and `gemini-2.0-flash` have reached end-of-life and have been retired by Google.
- **Recommended Stable Workhorse:** `gemini-2.5-flash` is currently Google's primary price-performance, low-latency model for high-volume clinical reasoning tasks requiring structured JSON outputs.
- **Frontier Alternatives:** `gemini-3.5-flash` and `gemini-3.8-flash` are also fully supported via the `GEMINI_MODEL` environment variable.
- **API Invocation Architecture:**
  - **Dual-Mode Engine:** If the official `google-genai` Python SDK is installed in the runtime environment (`from google import genai`), the client automatically utilizes native `client.models.generate_content(...)`.
  - **Resilient Fallback:** If `google-genai` is not installed, the client seamlessly routes outbound HTTPS requests via the official Google Gemini REST protocol (`/v1beta/models/{model}:generateContent`) with `x-goog-api-key` header authentication and `responseMimeType: "application/json"`.

---

## 6. Evaluation Methodology & Disagreement Analysis

Evaluation isolates three distinct performance vectors:
- **Phase 3 ML Model:** Area under ROC curve, operating thresholds (0.20 alert / 0.50 tier-1).
- **Phase 4 SafetyEngine:** Deterministic census lookup against 17,042 DailyMed positive pairs.
- **Gemini Reasoning Layer:** Evaluated on a balanced benchmark:
  - 50 Ground Truth Known Positive Pairs (`label=1` from DailyMed census).
  - 50 Sampled-Unobserved Candidate Pairs (`label=0`, explicitly labeled as non-documented, never "proven safe").
  - Outputs Precision, Recall, F1, Phase 4 agreement rate, and p50/p95 latency.

### 6.1 Disagreement Analysis Taxonomy

When Gemini and Phase 4 diverge, the disagreement is classified into one of the following clinical categories without altering Phase 4 deterministic findings:
1. `GEMINI_ESCALATION`: Phase 4 assessed `ADVISORY` / `REVIEW`, but Gemini elevated the alert to `CRITICAL` based on life-threatening pharmacological risk. (Demonstrated in live smoke test: Warfarin + Amiodarone).
2. `GEMINI_DEESCALATION`: Phase 4 assessed `CRITICAL`, but Gemini assessed `ADVISORY` / `REVIEW`. Phase 4 `CRITICAL` alert remains authoritative.
3. `UNOBSERVED_FLAGGED`: Ground truth is unobserved (`label=0`), but Gemini flagged potential pharmacological risk. Flagged for clinician review.
4. `DOCUMENTED_MISSED`: Ground truth is DailyMed documented (`label=1`), but Gemini classified as no interaction. Phase 4 positive finding is preserved.
5. `API_FALLBACK`: Gemini call failed or timed out; fail-safe fallback preserved Phase 4 finding with `assessment=null`, `gemini_agreement=null`, and `assessment_source="PHASE4_FALLBACK"`.

### 6.2 Controlled Evaluation Execution

The evaluation suite supports controlled batching with pacing delays to prevent API rate-limiting:
```bash
# Run a controlled 10-pair evaluation (5 positive + 5 unobserved, 1.0s pace):
python scripts/run_gemini_evaluation.py --samples-per-class 5 --pace 1.0

# Run the full 100-pair benchmark:
python scripts/run_gemini_evaluation.py --samples-per-class 50 --pace 1.5
```
Reports are automatically saved to:
- `reports/gemini_evaluation_results.json`
- `reports/gemini_disagreement_analysis.md`
