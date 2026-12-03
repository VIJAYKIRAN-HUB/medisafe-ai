"""
MediSafe AI — Uncertainty & Confidence Assessment Engine
Module: src/safety/uncertainty.py

Implements deterministic confidence classification incorporating lessons from Phase 3 error forensics:
- 65.1% of False Negatives in Phase 3 had zero ATC prefix overlap.
- 42.0% of False Negatives had train_degree_sum < 10.
- 36.8% were associated with cold-start novel entities.

Confidence Tiers:
- HIGH_CONFIDENCE: Known DailyMed documented interaction, or strong ML signal on densely connected, fully mapped drugs.
- MODERATE_CONFIDENCE: Established drugs with consistent ontology features and unambiguous model signals.
- LOW_CONFIDENCE_REVIEW: Sparse entities (degree < 10), cold-start drugs, missing ATC ontology, zero prefix overlap, or boundary probabilities.
"""

from typing import List, Optional

from src.safety.schemas import (
    ConfidenceLevel,
    EvidenceFinding,
    EvidenceStatus,
    MLPrediction,
    NormalizedDrug,
    UncertaintyAssessment
)


class UncertaintyEngine:
    """
    Deterministic uncertainty and confidence assessor.
    Prevents black-box overconfidence and flags data sparsity hazards.
    """

    def assess_uncertainty(
        self,
        drug_a: NormalizedDrug,
        drug_b: NormalizedDrug,
        evidence: EvidenceFinding,
        ml_prediction: Optional[MLPrediction] = None
    ) -> UncertaintyAssessment:
        """
        Produce deterministic confidence assessment and uncertainty reasons.
        """
        reasons: List[str] = []

        # Graph degrees
        deg_a = drug_a.train_degree
        deg_b = drug_b.train_degree
        degree_sum = deg_a + deg_b
        is_cold_start = (deg_a == 0 or deg_b == 0)

        # ATC properties
        atc_missing = (len(drug_a.atc_codes) == 0 or len(drug_b.atc_codes) == 0)

        # Prefix depth
        if ml_prediction and "max_atc_prefix_depth" in ml_prediction.features_vector:
            max_prefix = int(ml_prediction.features_vector["max_atc_prefix_depth"])
        else:
            # Fallback direct compute if ml_prediction not provided
            max_prefix = 0
            for ca in drug_a.atc_codes:
                for cb in drug_b.atc_codes:
                    d = sum(1 for a, b in zip(ca, cb) if a == b)
                    if d > max_prefix:
                        max_prefix = d

        prob = ml_prediction.model_probability if ml_prediction else None

        # Check sparsity drivers
        if not drug_a.is_ontology_mapped or not drug_b.is_ontology_mapped:
            reasons.append("One or both drugs lack complete ontology mapping in master database.")

        if is_cold_start:
            reasons.append("Cold-start entity: drug was not observed during training graph materialization.")

        if degree_sum < 10:
            reasons.append(
                f"Severe entity sparsity: training degree sum ({degree_sum}) is under 10 (elevated false-negative risk)."
            )

        if atc_missing:
            reasons.append("Missing WHO ATC classification code for at least one medication.")

        if max_prefix == 0 and not is_cold_start:
            reasons.append(
                "Zero taxonomic overlap (max ATC prefix = 0): interaction may be cross-organ or CYP-mediated."
            )

        if prob is not None and 0.15 <= prob <= 0.25:
            reasons.append(
                f"Model probability ({prob:.4f}) is adjacent to operating decision boundary (0.20)."
            )

        # Deterministic Classification
        # Case A: Known DailyMed documented interaction
        if evidence.evidence_status == EvidenceStatus.KNOWN_DOCUMENTED_INTERACTION:
            confidence = ConfidenceLevel.HIGH_CONFIDENCE
            guidance = "Documented FDA DailyMed interaction package insert evidence available."

        # Case B: Significant data sparsity / cold-start / boundary -> LOW_CONFIDENCE_REVIEW
        elif (
            not drug_a.is_ontology_mapped
            or not drug_b.is_ontology_mapped
            or is_cold_start
            or degree_sum < 10
            or atc_missing
            or (max_prefix == 0 and degree_sum < 50)
            or (prob is not None and 0.15 <= prob <= 0.25)
        ):
            confidence = ConfidenceLevel.LOW_CONFIDENCE_REVIEW
            guidance = (
                "Data sparsity detected. Pharmacist/physician manual review strongly recommended "
                "to evaluate potential cross-class or pharmacokinetic interaction."
            )

        # Case C: High model certainty on well-characterized entities
        elif (
            prob is not None
            and (prob >= 0.70 or prob <= 0.05)
            and degree_sum >= 50
            and max_prefix >= 2
            and drug_a.pubchem_cid
            and drug_b.pubchem_cid
        ):
            confidence = ConfidenceLevel.HIGH_CONFIDENCE
            guidance = "Strong concordance across topological and pharmacological features."

        # Case D: Standard moderate confidence
        else:
            confidence = ConfidenceLevel.MODERATE_CONFIDENCE
            guidance = "Standard feature coverage available; statistical pattern recognized."

        return UncertaintyAssessment(
            confidence_level=confidence,
            train_degree_sum=degree_sum,
            max_atc_prefix_depth=max_prefix,
            is_cold_start_entity=is_cold_start,
            atc_missing_flag=atc_missing,
            uncertainty_reasons=reasons,
            mitigation_guidance=guidance
        )
