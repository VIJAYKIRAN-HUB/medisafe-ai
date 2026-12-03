# MediSafe AI — Live Hackathon Demonstration Checklist

---

## 1. Pre-Demonstration Verification (5 Minutes Prior)

- [ ] **FastAPI Backend Service Active**:
  Verify endpoint `curl -f http://localhost:8000/health` returns `{"status":"ok"}`.
- [ ] **Readiness Probe Active**:
  Verify endpoint `curl -f http://localhost:8000/ready` returns `{"status":"ready","database":"connected"}`.
- [ ] **React Frontend Running**:
  Verify frontend is accessible at `http://localhost:5173`.
- [ ] **Database Seeded**:
  Run `python scripts/seed_demo.py` to ensure synthetic users and clinical scenarios are populated.
- [ ] **Demo Accounts Ready**:
  - Clinician: `demo.clinician@hospital.org` / `DemoPassword2026!`
  - Reviewer: `demo.reviewer@hospital.org` / `DemoPassword2026!`
  - Admin: `demo.admin@hospital.org` / `DemoPassword2026!`
- [ ] **Synthetic Clinical Data Confirmed**:
  Verify zero real patient names or sensitive identifiers are present in test assets.
- [ ] **Browser Window Prepared**:
  Open clean incognito window navigated to `http://localhost:5173`.
- [ ] **Fallback Protocol Memorized**:
  Manual input fallback (`Warfarin + Amiodarone`) ready if live document OCR encounters slow network conditions.

---

## 2. Live Demonstration Flow (3–5 Minutes)

- [ ] **1. Introduction (0:30)**: State problem of adverse drug interactions and fragmented prescription records.
- [ ] **2. Ingestion (1:00)**: Upload synthetic prescription or submit multi-drug list.
- [ ] **3. Extraction & Normalization (1:30)**: Highlight deterministic resolution against 3,346 master entities.
- [ ] **4. Evidence & Finding (2:00)**: Show `CRITICAL` decision for Warfarin + Amiodarone with FDA DailyMed citations.
- [ ] **5. Refusal to Guess (2:30)**: Submit unresolved candidate; explain the mandatory `phase4_eligible` safety gate.
- [ ] **6. Human Review Console (3:15)**: Log in as Reviewer; show additive review action without mutating AI finding.
- [ ] **7. Persistent History & Audit (3:45)**: Refresh page to prove PostgreSQL persistence and tamper-evident audit trail.
- [ ] **8. Safety Closing (4:00)**: Reiterate that MediSafe AI is an assistive decision-support copilot, not an autonomous prescriber.

---

## 3. Contingency & Fallback Procedures

| Failure Event | Contingency Action | Talking Point |
| :--- | :--- | :--- |
| **Live OCR Network Slowdown** | Switch to manual regimen input (`Warfarin 5 mg` + `Amiodarone 200 mg`). | *"Our pipeline supports both multi-page document OCR and instantaneous manual regimen entry for emergency room triage."* |
| **Database Connection Interruption** | Point out that core safety inference continues in-memory with sub-20ms latency. | *"Our clinical decision logic is completely decoupled from database state, ensuring clinical continuity."* |
| **Browser Display Glitch** | Refresh page or switch to secondary tab. | *"All state is backed by PostgreSQL persistence, so refreshing restores exact analysis state immediately."* |
