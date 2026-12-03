"""
MediSafe AI — Unified Medication Safety Decision Engine
Module: src/safety/safety_engine.py

Integrates:
1. Deterministic Normalization & Master Ontology Resolution
2. Authoritative FDA DailyMed Known Interaction Lookup
3. Phase 3 HistGradientBoosting ML Inference (23 features)
4. Deterministic Uncertainty & Entity Sparsity Classification
5. Duplicate Medication & Same-Class Therapy Detection
6. Two-Tier Alert Policy & Deterministic Precedence
7. Evidence-Backed Clinical Explanations & Disclaimers
8. Structured, Tamper-Evident Audit Logging

Usage:
    engine = SafetyEngine()
    response = engine.analyze_medications(["Warfarin", "Amiodarone", "Aspirin"])
"""

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple, Set

from src.safety.schemas import (
    ConfidenceLevel,
    DecisionStatus,
    DuplicateFinding,
    EvidenceFinding,
    EvidenceStatus,
    MLPrediction,
    NormalizedDrug,
    SafetyAnalysisRequest,
    SafetyAnalysisResponse,
    SafetyFinding,
    UncertaintyAssessment
)
from src.safety.normalizer import DrugNormalizer
from src.safety.evidence import EvidenceEngine
from src.safety.ml_predictor import MLPredictor
from src.safety.uncertainty import UncertaintyEngine
from src.safety.duplicate_checker import DuplicateChecker
from src.safety.risk_engine import RiskEngine
from src.safety.decision_engine import DecisionEngine
from src.safety.explanation import ExplanationEngine
from src.safety.audit import AuditLogger

ENGINE_VERSION = "4.0.0-baseline"


class SafetyEngine:
    """
    Master safety decision engine orchestrating all clinical safety modules.
    """

    def __init__(
        self,
        drug_master_path: Optional[Path] = None,
        outcomes_csv_path: Optional[Path] = None,
        model_dir: Optional[Path] = None,
        features_csv_path: Optional[Path] = None,
        audit_log_path: Optional[Path] = None
    ):
        self.normalizer = DrugNormalizer(drug_master_path=drug_master_path)
        self.evidence_engine = EvidenceEngine(outcomes_csv_path=outcomes_csv_path)
        self.ml_predictor = MLPredictor(model_dir=model_dir, features_csv_path=features_csv_path)
        self.uncertainty_engine = UncertaintyEngine()
        self.duplicate_checker = DuplicateChecker()
        self.risk_engine = RiskEngine()
        self.decision_engine = DecisionEngine(risk_engine=self.risk_engine)
        self.explanation_engine = ExplanationEngine()
        self.audit_logger = AuditLogger(audit_log_path=audit_log_path)
        self.engine_version = ENGINE_VERSION

    def _enrich_drug_degree(self, drug: NormalizedDrug) -> NormalizedDrug:
        """Attach training graph degree to normalized drug."""
        deg = self.ml_predictor.train_degrees.get(drug.canonical_name, 0)
        drug.train_degree = deg
        return drug

    def analyze_pair(self, drug_a_raw: str, drug_b_raw: str) -> SafetyFinding:
        """
        Analyze an isolated pair of medication names.
        """
        # 1. Normalize and canonicalize pair
        norm_a, norm_b, pid = self.normalizer.normalize_pair(drug_a_raw, drug_b_raw)
        norm_a = self._enrich_drug_degree(norm_a)
        norm_b = self._enrich_drug_degree(norm_b)

        # 2. Known Interaction Evidence Lookup
        evidence = self.evidence_engine.lookup_evidence(norm_a, norm_b)

        # 3. Machine Learning Inference
        ml_prediction = None
        try:
            ml_prediction = self.ml_predictor.predict_pair(norm_a, norm_b)
        except Exception as e:
            # If feature extraction or inference fails on unknown entity, fall back safely
            pass

        # 4. Uncertainty & Confidence Assessment
        uncertainty = self.uncertainty_engine.assess_uncertainty(
            norm_a, norm_b, evidence, ml_prediction
        )

        # 5. Deterministic Safety Decision
        decision, confidence, rationales = self.decision_engine.decide_pair_safety(
            norm_a, norm_b, evidence, ml_prediction, uncertainty
        )

        # 6. Structured Clinical Explanation
        explanation = self.explanation_engine.generate_explanation(
            norm_a, norm_b, decision, confidence, evidence, ml_prediction, uncertainty, rationales
        )

        return SafetyFinding(
            pair_id=pid,
            drug_a_raw=drug_a_raw,
            drug_b_raw=drug_b_raw,
            drug_a_canonical=norm_a.canonical_name,
            drug_b_canonical=norm_b.canonical_name,
            decision=decision,
            confidence=confidence,
            evidence_status=evidence.evidence_status,
            model_probability=ml_prediction.model_probability if ml_prediction else None,
            requires_professional_review=True,
            explanation=explanation,
            evidence_finding=evidence,
            ml_prediction=ml_prediction,
            uncertainty=uncertainty
        )

    def analyze_medications(
        self,
        medications: List[str],
        patient_context: Optional[Dict[str, Any]] = None
    ) -> SafetyAnalysisResponse:
        """
        Comprehensive medication regimen safety analysis.
        Scans all pairwise combinations, identifies duplicates, and outputs auditable findings.
        """
        analysis_id = str(uuid.uuid4())
        now_utc = datetime.now(timezone.utc).isoformat()

        if not medications:
            empty_audit = self.audit_logger.create_audit_record(
                engine_version=self.engine_version,
                input_medications=[],
                normalized_medications=[],
                findings=[],
                duplicates=[],
                overall_status=DecisionStatus.NO_DOCUMENTED_INTERACTION
            )
            return SafetyAnalysisResponse(
                analysis_id=analysis_id,
                engine_version=self.engine_version,
                timestamp_utc=now_utc,
                overall_status=DecisionStatus.NO_DOCUMENTED_INTERACTION,
                medications_input=[],
                medications_normalized=[],
                findings=[],
                duplicates=[],
                audit_record=empty_audit,
                requires_professional_review=False
            )

        # 1. Normalize individual medications
        normalized_drugs: List[NormalizedDrug] = []
        for raw in medications:
            if not raw or not raw.strip():
                continue
            norm = self.normalizer.normalize_drug(raw)
            norm = self._enrich_drug_degree(norm)
            normalized_drugs.append(norm)

        # 2. Check for Duplicates & Same-Class Combinations
        duplicates = self.duplicate_checker.check_duplicates(normalized_drugs)

        # 3. Analyze all unique drug pairs (grouping duplicate entries to avoid self-pairs)
        findings: List[SafetyFinding] = []
        evaluated_pairs: Set[str] = set()

        n = len(normalized_drugs)
        for i in range(n):
            for j in range(i + 1, n):
                d1 = normalized_drugs[i]
                d2 = normalized_drugs[j]

                # Skip identical drug pairs in pair interaction analysis (handled by duplicate checker)
                if d1.canonical_name == d2.canonical_name:
                    continue

                da, db = (d1, d2) if d1.canonical_name < d2.canonical_name else (d2, d1)
                pair_key = f"{da.canonical_name}||{db.canonical_name}"

                if pair_key in evaluated_pairs:
                    continue
                evaluated_pairs.add(pair_key)

                finding = self.analyze_pair(da.raw_name, db.raw_name)
                findings.append(finding)

        # 4. Compute Aggregate Regimen Safety Status
        if any(f.decision == DecisionStatus.CRITICAL for f in findings):
            overall_status = DecisionStatus.CRITICAL
        elif any(f.decision == DecisionStatus.ADVISORY for f in findings) or len(duplicates) > 0:
            overall_status = DecisionStatus.ADVISORY
        elif any(f.decision == DecisionStatus.REVIEW for f in findings):
            overall_status = DecisionStatus.REVIEW
        else:
            overall_status = DecisionStatus.NO_DOCUMENTED_INTERACTION

        # 5. Create and log immutable audit record
        audit_record = self.audit_logger.create_audit_record(
            engine_version=self.engine_version,
            input_medications=medications,
            normalized_medications=[d.canonical_name for d in normalized_drugs],
            findings=findings,
            duplicates=duplicates,
            overall_status=overall_status
        )
        self.audit_logger.log_transaction(audit_record, detailed_findings=findings)

        # Serialize normalized drugs for response
        norm_summary = [
            {
                "raw_name": d.raw_name,
                "canonical_name": d.canonical_name,
                "display_name": d.display_name,
                "pubchem_cid": d.pubchem_cid,
                "atc_codes": d.atc_codes,
                "is_ontology_mapped": d.is_ontology_mapped,
                "train_degree": d.train_degree
            }
            for d in normalized_drugs
        ]

        return SafetyAnalysisResponse(
            analysis_id=analysis_id,
            engine_version=self.engine_version,
            timestamp_utc=now_utc,
            overall_status=overall_status,
            medications_input=medications,
            medications_normalized=norm_summary,
            findings=findings,
            duplicates=duplicates,
            audit_record=audit_record,
            requires_professional_review=True
        )
