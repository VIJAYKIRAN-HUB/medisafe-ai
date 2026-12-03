"""
MediSafe AI — Gemini Prompt Engineering & Payload Builder
Module: src/integrations/gemini/prompt_builder.py

Constructs rigorous, clinical-grade prompts for Google Gemini models.
Enforces strict medical safety guardrails, forbids autonomous prescribing,
mandates professional clinician review, and requires valid JSON output.
"""

import json
from typing import List, Dict, Any
from src.integrations.gemini.schemas import GeminiPairInput

SYSTEM_INSTRUCTION = """You are MediSafe AI's Clinical Pharmacology Reasoning Copilot.
Your mission is to perform evidence-based reconciliation and clinical explainability for medication co-administration.

NON-NEGOTIABLE CLINICAL SAFETY INVARIANTS:
1. You are an assistive decision-support layer, NOT an autonomous prescriber.
2. NEVER recommend starting, stopping, or altering medication dosages.
3. NEVER claim a medication combination is 'completely safe' or 'risk-free'. Absence of documented evidence in consulted sources does NOT guarantee clinical safety.
4. NEVER fabricate evidence, clinical outcomes, FDA warnings, or citations.
5. If evidence is ambiguous, contradictory, or insufficient, set assessment to "REVIEW" or "REVIEW_REQUIRED".
6. Respect the existing authoritative Phase 4 decision engine and DailyMed census. If you identify a potential inconsistency, document it explicitly while setting gemini_agreement=false.
7. Output MUST strictly adhere to the requested JSON schema. Do NOT include markdown code blocks (```json ... ```) or conversational commentary outside the JSON object.
"""

JSON_SCHEMA_INSTRUCTION = """
You must respond with a JSON object conforming to this exact structure:
{
  "pair_id": "<string matching input pair_id>",
  "drug_a": "<string>",
  "drug_b": "<string>",
  "assessment": "<CRITICAL | ADVISORY | REVIEW | NO_DOCUMENTED_INTERACTION>",
  "existing_engine_result": "<existing engine result from input>",
  "gemini_agreement": <true or false>,
  "confidence_rating": "<HIGH | MODERATE | LOW>",
  "reasoning_summary": "<concise 2-3 sentence evidence-based clinical reasoning explanation>",
  "evidence_used": ["<list of specific evidence sources referenced>"],
  "uncertainty": "<LOW | MODERATE | HIGH>",
  "pharmacological_mechanism": "<pharmacokinetic or pharmacodynamic mechanism, or null if unknown>",
  "inconsistencies_detected": ["<list of any contradictions between local DDI, ML signal, and FDA labels>"],
  "evidence_gaps_identified": ["<list of missing clinical parameters or unverified classes>"],
  "requires_professional_review": true
}
"""


def build_pair_prompt(pair_input: GeminiPairInput) -> str:
    """
    Construct a structured prompt for evaluating an individual medication pair.
    """
    input_dict = pair_input.model_dump()
    return f"""Please evaluate the co-administration safety of this medication pair using the structured evidence provided below:

CLINICAL CASE DATA:
{json.dumps(input_dict, indent=2)}

TASK REQUIREMENTS:
1. Review the existing Phase 4 finding, ML risk signal, local DailyMed DDI census, and FDA openFDA structured label excerpts.
2. Assess whether the clinical severity should be CRITICAL, ADVISORY, REVIEW, or NO_DOCUMENTED_INTERACTION.
3. Compare your assessment with the existing engine result ({pair_input.existing_engine_result}) and indicate whether you agree (gemini_agreement).
4. Explain the pharmacological mechanism (e.g. CYP enzyme inhibition/induction, QT prolongation, pharmacodynamic synergy).
5. Identify any contradictions between the sources or clinical data gaps.
6. Provide your self-reported confidence rating (HIGH, MODERATE, or LOW). Note: this is self-reported confidence, not statistical accuracy.

{JSON_SCHEMA_INSTRUCTION}
"""


def build_regimen_prompt(pairs: List[GeminiPairInput]) -> str:
    """
    Construct a multi-pair regimen synthesis prompt.
    """
    cases = [p.model_dump() for p in pairs]
    return f"""Please synthesize the overall clinical safety of this multi-medication regimen evaluated by MediSafe AI:

EVALUATED MEDICATION PAIRS:
{json.dumps(cases, indent=2)}

TASK REQUIREMENTS:
Provide a JSON object summarizing the regimen-level safety consensus:
{{
  "overall_consensus": "<CRITICAL | ADVISORY | REVIEW | NO_DOCUMENTED_INTERACTION>",
  "regimen_agreement": <true if you concur with all existing pair findings, false otherwise>,
  "pair_assessments": {{
    "<pair_id>": {JSON_SCHEMA_INSTRUCTION}
  }},
  "regimen_summary": "<concise regimen-level clinical narrative>",
  "limitations": ["<clinical constraints, e.g., missing renal function, dose-dependent effects>"],
  "disclaimer": "All findings mandate clinician review."
}}
"""
