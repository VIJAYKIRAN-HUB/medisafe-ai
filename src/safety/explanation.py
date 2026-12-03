"""
MediSafe AI — Safety Explanation Engine
Module: src/safety/explanation.py

Generates transparent, evidence-backed clinical explanations for safety decisions.
Adheres strictly to the core safety principles:
- Never generates unsupported clinical claims or speculative mechanisms.
- Clearly distinguishes FDA DailyMed documented outcomes from statistical ML pattern predictions.
- Explicitly states that absence of documented interaction != clinical safety.
- Mandates clinical review by a licensed healthcare professional.
"""

from typing import List, Optional

from src.safety.schemas import (
    ConfidenceLevel,
    DecisionStatus,
    EvidenceFinding,
    EvidenceStatus,
    MLPrediction,
    NormalizedDrug,
    SafetyExplanation,
    UncertaintyAssessment
)


class ExplanationEngine:
    """
    Generates human-readable, auditable clinical explanations for safety findings.
    """

    def generate_explanation(
        self,
        drug_a: NormalizedDrug,
        drug_b: NormalizedDrug,
        decision: DecisionStatus,
        confidence: ConfidenceLevel,
        evidence: EvidenceFinding,
        ml_prediction: Optional[MLPrediction],
        uncertainty: UncertaintyAssessment,
        decision_rationales: List[str]
    ) -> SafetyExplanation:
        """
        Assemble comprehensive structured explanation.
        """
        why_flagged = list(decision_rationales)
        clinical_evidence: List[str] = []
        uncertainty_notes = list(uncertainty.uncertainty_reasons)

        prob_str = f"{ml_prediction.model_probability:.4f}" if ml_prediction else "N/A"

        # 1. Clinical Evidence Section
        if evidence.evidence_status == EvidenceStatus.KNOWN_DOCUMENTED_INTERACTION:
            for out in evidence.interaction_outcomes:
                clinical_evidence.append(f"FDA DailyMed Documented Outcome: {out}")
        elif evidence.evidence_status == EvidenceStatus.NO_DOCUMENTED_INTERACTION_FOUND:
            clinical_evidence.append(
                "No documented drug-drug interaction found in FDA DailyMed package insert corpus."
            )
        else:
            clinical_evidence.append(
                "Insufficient evidence: one or both medications lack complete mapping in master ontology."
            )

        # 2. Model Signal Interpretation
        if ml_prediction is not None:
            p = ml_prediction.model_probability
            if p >= 0.50:
                model_interp = (
                    f"HistGradientBoosting model assigned high interaction probability ({prob_str} >= 0.50, Tier 1). "
                    "This reflects a strong learned statistical pattern across ATC taxonomic overlap and network hub degrees. "
                    "This is an algorithmic risk signal, not an autonomous clinical confirmation."
                )
            elif 0.20 <= p < 0.50:
                model_interp = (
                    f"HistGradientBoosting model assigned moderate interaction probability ({prob_str}, Tier 2 advisory range [0.20, 0.50)). "
                    "Meets the safety-screening sensitivity threshold."
                )
            else:
                model_interp = (
                    f"HistGradientBoosting model assigned low interaction probability ({prob_str} < 0.20). "
                    "The pair does not exhibit strong learned topological or pharmacological interaction patterns."
                )
        else:
            model_interp = "ML model inference was not executed for this pair."

        # 3. High-level Summary Sentence
        da_name = drug_a.display_name
        db_name = drug_b.display_name

        if decision == DecisionStatus.CRITICAL:
            summary = (
                f"CRITICAL SAFETY ALERT: Significant interaction risk identified between {da_name} and {db_name}. "
                "Immediate pharmacist/prescriber review required."
            )
        elif decision == DecisionStatus.ADVISORY:
            summary = (
                f"SAFETY ADVISORY: Potential interaction or monitoring consideration identified between {da_name} and {db_name}. "
                "Clinical verification advised."
            )
        elif decision == DecisionStatus.REVIEW:
            summary = (
                f"CLINICAL REVIEW REQUIRED: Insufficient evidence or data sparsity for {da_name} and {db_name}. "
                "Model predictions cannot be relied upon to rule out interaction risk."
            )
        else:
            summary = (
                f"NO DOCUMENTED INTERACTION: No interaction recorded in current FDA DailyMed evidence for {da_name} and {db_name}, "
                "and model screening probability is low. Does not guarantee absolute clinical safety."
            )

        return SafetyExplanation(
            summary=summary,
            why_flagged=why_flagged,
            clinical_evidence=clinical_evidence,
            model_signal_interpretation=model_interp,
            uncertainty_notes=uncertainty_notes,
            disclaimer=(
                "MediSafe AI is a clinical decision-support copilot, not an autonomous prescribing system. "
                "No documented interaction was found in the current evidence dataset. "
                "This does not guarantee or establish clinical safety. "
                "Professional review is still required."
            )
        )
