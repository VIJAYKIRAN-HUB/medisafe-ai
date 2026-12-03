# MediSafe AI — Clinical Safety Architecture & Governance Principles

---

## 1. Regulatory & Clinical Disclaimer

> **MANDATORY CLINICAL DISCLAIMER**:  
> **MediSafe AI is an assistive medication-safety decision-support tool. It does not provide medical diagnoses, treatment plans, or autonomous prescribing advice.**  
> - It is **not** a physician, pharmacist, or diagnostic system.
> - It does **not** adjust dosages, recommend therapies, or alter patient regimens.
> - Absence of a documented interaction does **not** indicate that co-administration is clinically safe.
> - Clinical responsibility rests solely with the attending licensed healthcare professional.

---

## 2. The Core Safety Philosophy: Refusing to Guess

In conventional software engineering, applications often return best-guess approximations. In clinical pharmacotherapy, a mistaken guess can be fatal. MediSafe AI operates on a fundamental safety invariant:

```
IF input confidence is insufficient OR drug identity is unresolvable:
    DO NOT GUESS.
    DO NOT PASS TO PHASE 4.
    BLOCK AUTOMATED CLEARANCE.
    ROUTE TO LICENSED PHARMACIST.
```

---

## 3. The 7 Pillars of Clinical Safety

### Pillar 1: Hybrid Evidence Architecture
- Known, established interactions are resolved deterministically against the **17,042 FDA DailyMed structured product labeling census**.
- Machine learning evaluates feature patterns for unstudied pairs, preventing reliance on static rule lists while maintaining evidence-backed citations.

### Pillar 2: Deterministic Uncertainty Classification
- The engine assesses entity sparsity and feature coverage for every pair.
- If data coverage is low, confidence is downgraded to `LOW_CONFIDENCE_REVIEW` and flagged for mandatory professional review.

### Pillar 3: Strict Normalization Handoff Gate
- Phase 5.6 enforces that only candidates with `processing_complete == True` and `phase4_eligible == True` can pass canonical names into Phase 4.
- Unresolved, ambiguous, or invalid strings are stopped at the boundary.

### Pillar 4: Non-Destructive Human-in-the-Loop Review
- Pharmacist decisions (`CONFIRMED`, `DISMISSED`, `NEEDS_MORE_INFORMATION`) are stored additively in `review_actions`.
- The original AI finding remains permanently immutable, ensuring that automated predictions and human decisions are never conflated.

### Pillar 5: Append-Only Compliance Audit Trail
- Every critical event (login, analysis, review action, file upload) is dual-written to PostgreSQL and an append-only compliance log (`safety_audit_log.jsonl`).
- Records receive unique UUIDs and cannot be updated or deleted.

### Pillar 6: Elimination of False Clinical Claims
- The system never outputs terms like `"SAFE"`, `"COMPLETELY SAFE"`, or `"APPROVED"`.
- It uses strictly defined clinical classifications: `CRITICAL`, `ADVISORY`, `REVIEW`, and `NO_DOCUMENTED_INTERACTION`.

### Pillar 7: Total Prescribing Isolation
- Zero prescribing logic exists in the system.
- Zero dosage recommendation or treatment modification algorithms exist.
- The system acts strictly as an analytical copilot.
