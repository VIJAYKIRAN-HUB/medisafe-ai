"""
MediSafe AI — Risk Aggregation Engine
Module: src/safety/risk_engine.py

Aggregates multiple safety inputs into transparent, auditable risk evaluations:
- Known FDA DailyMed evidence
- Model predicted probability (HistGradientBoosting full_1to2)
- Uncertainty flags (degree sparsity, taxonomic disparity, cold-start)
- Clinical outcome severity indicators

Design Principle:
- No arbitrary black-box weighted score.
- Every risk determination is traceable to discrete, verifiable signals.
"""

from typing import Dict, List, Optional, Set, Tuple, Any

from src.safety.schemas import (
    ConfidenceLevel,
    DecisionStatus,
    EvidenceFinding,
    EvidenceStatus,
    MLPrediction,
    NormalizedDrug,
    UncertaintyAssessment
)

# Acute high-risk clinical keywords extracted from FDA DailyMed outcome phrases
ACUTE_HAZARD_KEYWORDS: Set[str] = {
    "bleeding risk", "increase bleeding risk", "gi bleeding", "fatal bleeding",
    "respiratory depression", "increase respiratory depression",
    "serotonin syndrome", "qt prolongation", "torsades de pointes", "arrhythmia",
    "tachycardia", "severe hypotension", "hypotension", "hypoglycemia",
    "neurotoxicity", "nephrotoxicity", "hepatotoxicity", "cns depression",
    "rhabdomyolysis", "hyperkalemia", "seizure", "toxicity"
}


class RiskEngine:
    """
    Evaluates severity indicators and feature risk signals across normalized pairs.
    """

    def has_acute_hazard_outcomes(self, outcomes: List[str]) -> Tuple[bool, List[str]]:
        """
        Check if documented interaction outcomes contain high-acuity hazard phrases.
        """
        matched_hazards = []
        for out in outcomes:
            o_lower = out.lower()
            for kw in ACUTE_HAZARD_KEYWORDS:
                if kw in o_lower:
                    matched_hazards.append(out)
                    break
        return (len(matched_hazards) > 0, matched_hazards)

    def evaluate_risk_profile(
        self,
        drug_a: NormalizedDrug,
        drug_b: NormalizedDrug,
        evidence: EvidenceFinding,
        ml_prediction: Optional[MLPrediction],
        uncertainty: UncertaintyAssessment
    ) -> Dict[str, Any]:
        """
        Produce structured risk profile summarizing signals.
        """
        is_known = (evidence.evidence_status == EvidenceStatus.KNOWN_DOCUMENTED_INTERACTION)
        has_acute, acute_list = self.has_acute_hazard_outcomes(evidence.interaction_outcomes)

        prob = ml_prediction.model_probability if ml_prediction else 0.0

        is_tier1_ml = (prob >= 0.50)
        is_tier2_ml = (0.20 <= prob < 0.50)

        return {
            "is_known_interaction": is_known,
            "has_acute_hazard": has_acute,
            "acute_outcomes": acute_list,
            "all_outcomes": evidence.interaction_outcomes,
            "model_probability": prob,
            "is_tier1_ml": is_tier1_ml,
            "is_tier2_ml": is_tier2_ml,
            "confidence_level": uncertainty.confidence_level,
            "sparsity_reasons": uncertainty.uncertainty_reasons,
            "atc_prefix_depth": uncertainty.max_atc_prefix_depth,
            "degree_sum": uncertainty.train_degree_sum
        }
