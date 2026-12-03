# MediSafe AI — Live Medication Knowledge & Evidence Integration Guide

**Document:** `docs/LIVE_EVIDENCE.md`  
**Phase:** Phase 11 — Live Medication Knowledge & Evidence Integration  
**Status:** Feature Complete — Integrated & Validated  
**Safety Invariant:** Zero modification to Phase 4 (`v4.0.0-baseline`) or Phase 5.6 (`v5.6.0`) core logic  

---

## 1. Executive Summary & Architecture

Phase 11 extends MediSafe AI from a closed-world medication safety model into an **evidence-assisted medication safety copilot**. It enriches the existing authoritative FDA DailyMed known-interaction census with real-time terminological standardization from the National Library of Medicine (NLM) RxNorm API and structured labeling evidence from the FDA openFDA Drug Labeling API.

```
                    ┌────────────────────────────┐
                    │    INPUT (OCR / Manual)    │
                    └─────────────┬──────────────┘
                                  │
                                  ▼
                    ┌────────────────────────────┐
                    │  Phase 5.6 Normalization   │
                    │   Authoritative Catalog    │
                    │ (data/processed/drug_master│
                    └─────────────┬──────────────┘
                                  │
                                  ▼
                    ┌────────────────────────────┐
                    │     Safety Handoff Gate    │
                    │  (phase4_eligible == True) │
                    └─────────────┬──────────────┘
                                  │
            ┌─────────────────────┴─────────────────────┐
            ▼                                           ▼
┌───────────────────────────┐               ┌───────────────────────────┐
│   Phase 4 SafetyEngine    │               │  Live Evidence Layer      │
│  (v4.0.0-baseline CORE)   │               │                           │
│ - Authoritative DailyMed  │               │ - NLM RxNorm Concept &    │
│   17,042 positive pairs   │               │   Ingredient Resolution   │
│ - HistGradientBoosting ML │               │ - openFDA Structured SPL  │
│   risk classification     │               │   Label Text & Warnings   │
│ - Uncertainty & Duplicate │               │ - Direct Pair Interaction │
│   Therapy Detection       │               │   Text Matching           │
└─────────────┬─────────────┘               └─────────────┬─────────────┘
              │                                           │
              └─────────────────────┬─────────────────────┘
                                    │
                                    ▼
                    ┌────────────────────────────┐
                    │   Evidence Reconciliation  │
                    │ - 5-Level Precedence Order │
                    │ - Provenance & Limitations │
                    │ - Zero "No Evidence = Safe"│
                    └─────────────┬──────────────┘
                                  │
                                  ▼
                    ┌────────────────────────────┐
                    │  Enriched Response & UI    │
                    │  (Results.tsx + Findings)  │
                    └────────────────────────────┘
```

---

## 2. NLM RxNorm Integration

### 2.1 Purpose
NLM RxNorm provides normalized naming for clinical drugs and links names to active ingredients and drug vocabularies:
- Resolves raw medication text to unambiguous **RxCUI** concepts.
- Identifies active pharmaceutical ingredients (**IN**) and precise ingredients (**PIN**).
- Preserves clinically relevant distinctions between ingredients, clinical drugs (**SCD**), and branded products (**SBD** / **BN**).

### 2.2 Endpoints Used
- Exact Match: `GET /REST/rxcui.json?name={name}`
- Approximate Match: `GET /REST/approximateTerm.json?term={term}&maxEntries=5`
- Concept Properties: `GET /REST/rxcui/{rxcui}/properties.json`
- Related Ingredients: `GET /REST/rxcui/{rxcui}/related.json?tty=IN+PIN`

### 2.3 Status Classifications
- `RESOLVED`: Unambiguous single concept match (exact or high-confidence approximate match).
- `AMBIGUOUS`: Multiple concept candidates returned with close score margins (< 0.10).
- `UNRESOLVED`: Term not found in RxNorm terminology.
- `API_UNAVAILABLE`: Network timeout or connection failure (non-blocking fallback to local normalization).
- `RATE_LIMITED`: HTTP 429 response handled with bounded backoff.

---

## 3. FDA openFDA Drug Labeling Integration

### 3.1 Purpose
The openFDA drug label endpoint provides access to official FDA Structured Product Labels (SPL) submitted by manufacturers:
- **Boxed Warnings:** Major life-threatening hazards and regulatory warnings.
- **Contraindications:** Conditions where co-administration is strictly prohibited.
- **Drug Interactions:** Pharmacokinetic and pharmacodynamic interactions documented in labeling.
- **Warnings and Precautions:** Monitoring guidelines and adverse event mitigation.

### 3.2 Bounded Text & Provenance
To avoid bloated JSON payloads and UI degradation:
- Section excerpts are cleaned of XML/HTML markup and capped at **600 characters** per section.
- Direct links to DailyMed web SPL views are constructed from the label's `spl_set_id`:
  `https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid={spl_set_id}`.

---

## 4. Direct Pair Evidence vs. Individual Label Warnings

A critical safety invariant is that **individual drug labels mentioning general interactions must NEVER be confused with proof that two specific co-administered drugs interact.**

For any drug pair $(Drug_A, Drug_B)$:
- `DIRECT_PAIR_INTERACTION_FOUND`: $Drug_A$'s label explicitly names $Drug_B$ (or its aliases/ingredients), or vice versa.
- `LOCAL_AUTHORITATIVE_INTERACTION_FOUND`: Pair is documented in the authoritative 17,042-pair DailyMed census.
- `DRUG_A_INTERACTIONS_MENTIONED`: $Drug_A$'s label discusses interactions, but does NOT mention $Drug_B$.
- `DRUG_B_INTERACTIONS_MENTIONED`: $Drug_B$'s label discusses interactions, but does NOT mention $Drug_A$.
- `BOTH_LABELS_RETRIEVED_NO_DIRECT_EVIDENCE`: Both labels were retrieved and examined; neither references the other.
- `LABELS_UNAVAILABLE`: One or both labels could not be retrieved from openFDA.
- `NO_DOCUMENTED_INTERACTION_FOUND`: No interaction documented across consulted authoritative sources.

> [!IMPORTANT]
> Generic warnings (`DRUG_A_INTERACTIONS_MENTIONED` or `BOTH_LABELS_RETRIEVED_NO_DIRECT_EVIDENCE`) are **never** reported as direct interaction evidence.

---

## 5. Evidence Reconciliation & Precedence Hierarchy

Evidence is reconciled according to a strict 5-level hierarchy:

| Precedence | Tier | Description | Action / Impact |
| :---: | :--- | :--- | :--- |
| **Level 1** | **Authoritative Local DDI** | 17,042 positive interaction pairs in local DailyMed census | Establishes `CRITICAL` or `ADVISORY` safety determination. Cannot be downgraded by live APIs. |
| **Level 2** | **Direct openFDA Pair Evidence** | Explicit mention of co-administered drug in FDA product label | Confirms pair hazard with official regulatory labeling excerpt and SPL link. |
| **Level 3** | **Individual Label Precautions** | Boxed warnings, class contraindications on individual drugs | Surfaces relevant clinical precautions requiring professional review. |
| **Level 4** | **Phase 3/4 ML Risk Signal** | HistGradientBoosting model probability & uncertainty | Surfaces probabilistic risk signal (`MODEL_RISK_SIGNAL`). Never treated as clinical truth. |
| **Level 5** | **Statistical Association** | Pharmacological / ATC code class similarity | Auxiliary background context. |

---

## 6. Durable PostgreSQL Caching & Resilience

To ensure high availability, prevent rate limits, and withstand third-party outages:
- **`external_drug_identity_cache`:** Caches RxNorm lookups keyed by sanitized lowercase medication name.
- **`external_evidence_cache`:** Caches openFDA labels keyed by sanitized drug name and evidence type.
- **Configurable TTL:** Default 7 days (`604,800` seconds).
- **Graceful Stale Fallback:** If an external API fails (network timeout, DNS failure, HTTP 429), expired cache records are used as a fallback and explicitly flagged with `stale: true` and `live_refresh_failed: true`.
- **Zero Sensitive Data:** Cache keys use only public drug names; patient context is strictly excluded.

---

## 7. Security & Boundaries

1. **Fixed Endpoints:** Only `https://rxnav.nlm.nih.gov/REST` and `https://api.fda.gov/drug/label.json` are queried. Arbitrary URL proxying is strictly prohibited.
2. **Payload Size Caps:** RxNorm responses are capped at 512 KB; openFDA responses are capped at 1 MB.
3. **No Auth Token Leaks:** Outbound HTTP client headers contain zero authorization credentials or bearer tokens.
4. **HTML Sanitization:** Raw XML and HTML tags are stripped from label text before serialization.

---

## 8. Clinical Safety Disclaimer

> [!CAUTION]
> **ABSOLUTE SAFETY INVARIANT:**
> Lack of documented interaction in NLM RxNorm or FDA openFDA labels does **NOT** indicate clinical safety.
> The system must NEVER report "Safe" or "No risk" based solely on the absence of external API results.
> MediSafe AI is an assistive decision-support tool. All clinical therapy decisions mandate professional review by a licensed healthcare professional.
