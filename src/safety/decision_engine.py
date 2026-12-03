"""
MediSafe AI — Decision Engine & Two-Tier Alert Policy
Module: src/safety/decision_engine.py

Executes deterministic policy precedence:
1. Priority 1: Authoritative Known Documented Interaction (FDA DailyMed)
   - Acute hazard outcome OR p >= 0.50 -> CRITICAL
   - Non-acute documented outcome -> ADVISORY
2. Priority 2: Unresolved / Missing Ontology Entities
   - INSUFFICIENT_EVIDENCE_UNRESOLVED or not is_ontology_mapped -> REVIEW
3. Priority 3: Strong Statistical ML Signal (p >= 0.50, Tier 1 Alert)
   - High/Moderate Confidence -> CRITICAL
   - Low Confidence/Sparse Entity -> REVIEW (elevated risk)
4. Priority 4: Moderate Statistical ML Signal (0.20 <= p < 0.50, Tier 2 Alert)
   - High/Moderate Confidence -> ADVISORY
   - Low Confidence/Sparse Entity -> REVIEW
5. Priority 5: Resolved Pair with No Documented Interaction (p < 0.20)
   - Fully mapped, canonical pair absent from DailyMed census -> NO_DOCUMENTED_INTERACTION
   - Confidence reflects model uncertainty (LOW_CONFIDENCE_REVIEW if sparse/cold-start, MODERATE/HIGH if well-characterized).
   - Mandatory disclaimer: Absence of documented interaction does not establish clinical safety.
"""

from typing import List, Optional, Tuple

from src.safety.schemas import (
    ConfidenceLevel,
    DecisionStatus,
    EvidenceFinding,
    EvidenceStatus,
    MLPrediction,
    NormalizedDrug,
    UncertaintyAssessment
)
from src.safety.risk_engine import RiskEngine


class DecisionEngine:
    """
    Deterministic safety decision engine implementing the two-tier clinical alert policy.
    """

    def __init__(self, risk_engine: Optional[RiskEngine] = None):
        self.risk_engine = risk_engine or RiskEngine()

    def decide_pair_safety(
        self,
        drug_a: NormalizedDrug,
        drug_b: NormalizedDrug,
        evidence: EvidenceFinding,
        ml_prediction: Optional[MLPrediction],
        uncertainty: UncertaintyAssessment
    ) -> Tuple[DecisionStatus, ConfidenceLevel, List[str]]:
        """
        Produce deterministic safety decision, confidence, and primary rationales.
        """
        rationales = []
        confidence = uncertainty.confidence_level
        prob = ml_prediction.model_probability if ml_prediction else None

        # ---------------------------------------------------------------------
        # PRIORITY 1: Known Documented Interaction (FDA DailyMed Census)
        # ---------------------------------------------------------------------
        if evidence.evidence_status == EvidenceStatus.KNOWN_DOCUMENTED_INTERACTION:
            has_acute, acute_list = self.risk_engine.has_acute_hazard_outcomes(evidence.interaction_outcomes)
            
            if has_acute:
                decision = DecisionStatus.CRITICAL
                rationales.append(
                    f"Documented FDA DailyMed interaction with acute hazard outcomes: {', '.join(acute_list)}."
                )
            elif prob is not None and prob >= 0.50:
                decision = DecisionStatus.CRITICAL
                rationales.append(
                    f"Documented FDA DailyMed interaction reinforced by strong model probability ({prob:.4f} >= 0.50)."
                )
            else:
                decision = DecisionStatus.ADVISORY
                rationales.append(
                    f"Documented FDA DailyMed interaction identified ({len(evidence.interaction_outcomes)} outcome phrases recorded)."
                )
            
            return decision, ConfidenceLevel.HIGH_CONFIDENCE, rationales

        # ---------------------------------------------------------------------
        # PRIORITY 2: Unresolved / Missing Ontology Entities
        # ---------------------------------------------------------------------
        if (
            evidence.evidence_status == EvidenceStatus.INSUFFICIENT_EVIDENCE_UNRESOLVED
            or not drug_a.is_ontology_mapped
            or not drug_b.is_ontology_mapped
        ):
            decision = DecisionStatus.REVIEW
            rationales.append(
                "One or both medications lack complete ontology mapping in master database. "
                "Insufficient evidence to evaluate interaction risk."
            )
            return decision, ConfidenceLevel.LOW_CONFIDENCE_REVIEW, rationales

        # ---------------------------------------------------------------------
        # PRIORITY 3: Strong Statistical ML Interaction Signal (p >= 0.50, Tier 1)
        # ---------------------------------------------------------------------
        if prob is not None and prob >= 0.50:
            if confidence == ConfidenceLevel.LOW_CONFIDENCE_REVIEW:
                decision = DecisionStatus.REVIEW
                rationales.append(
                    f"Strong statistical interaction probability ({prob:.4f} >= 0.50), but elevated uncertainty "
                    "due to entity sparsity or taxonomic disparity. Pharmacist manual review required."
                )
            else:
                decision = DecisionStatus.CRITICAL
                rationales.append(
                    f"Strong statistical interaction signal (model probability {prob:.4f} >= 0.50, Tier 1 interruptive threshold). "
                    "Note: Statistical prediction without DailyMed package insert documentation."
                )
            return decision, confidence, rationales

        # ---------------------------------------------------------------------
        # PRIORITY 4: Moderate Statistical ML Interaction Signal (0.20 <= p < 0.50, Tier 2)
        # ---------------------------------------------------------------------
        if prob is not None and 0.20 <= prob < 0.50:
            if confidence == ConfidenceLevel.LOW_CONFIDENCE_REVIEW:
                decision = DecisionStatus.REVIEW
                rationales.append(
                    f"Model probability ({prob:.4f}) meets safety-screening cutoff (0.20), but data sparsity indicates low confidence. "
                    "Manual clinical verification advised."
                )
            else:
                decision = DecisionStatus.ADVISORY
                rationales.append(
                    f"Moderate statistical interaction signal (model probability {prob:.4f} in Tier 2 advisory range [0.20, 0.50)). "
                    "Note: Statistical prediction without DailyMed package insert documentation."
                )
            return decision, confidence, rationales

        # ---------------------------------------------------------------------
        # PRIORITY 5: Resolved Pair with No Documented Interaction (p < 0.20)
        # ---------------------------------------------------------------------
        decision = DecisionStatus.NO_DOCUMENTED_INTERACTION
        prob_str = f"{prob:.4f}" if prob is not None else "0.0000"
        rationales.append(
            f"No documented interaction found in FDA DailyMed corpus and model probability ({prob_str}) "
            "is below safety threshold (0.20)."
        )
        rationales.append(
            "Note: Absence of documented interaction does not establish clinical safety. "
            "Professional review is still required."
        )
        if confidence == ConfidenceLevel.LOW_CONFIDENCE_REVIEW and uncertainty.uncertainty_reasons:
            rationales.append(
                f"Statistical uncertainty advisory: {'; '.join(uncertainty.uncertainty_reasons)}."
            )
        
        return decision, confidence, rationales
