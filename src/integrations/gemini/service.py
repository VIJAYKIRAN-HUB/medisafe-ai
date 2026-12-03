"""
MediSafe AI — Gemini Clinical Reasoning & Reconciliation Service
Module: src/integrations/gemini/service.py

High-level orchestration service for Google Gemini AI reasoning.
Binds Phase 4 deterministic findings and Phase 11 live evidence into
structured Gemini evaluations, enforcing non-overriding reconciliation,
observable telemetry, and strict fail-safe fallback behavior.
"""

import logging
import time
from typing import List, Dict, Optional, Any
from datetime import datetime, timezone

from src.integrations.gemini.client import GeminiClient
from src.integrations.gemini.schemas import (
    GeminiStatus,
    GeminiPairInput,
    GeminiPairAssessment,
    GeminiRegimenAssessment,
    GeminiTelemetry,
    GeminiConfidenceRating
)
from src.integrations.gemini.prompt_builder import build_pair_prompt, build_regimen_prompt
from src.integrations.gemini.exceptions import (
    GeminiError,
    GeminiAuthError,
    GeminiRateLimitError,
    GeminiQuotaError,
    GeminiTimeoutError,
    GeminiResponseError,
    GeminiConfigurationError
)

logger = logging.getLogger("medisafe.gemini.service")


class GeminiService:
    """
    Facade service orchestrating multi-agent consensus and clinical reasoning with Gemini.
    """

    def __init__(self, client: Optional[GeminiClient] = None):
        self.client = client or GeminiClient()

    def is_available(self) -> bool:
        """Check whether the Gemini client has credentials and is enabled."""
        return self.client.is_configured()

    def analyze_regimen(
        self,
        pair_findings: List[Any],
        live_evidence_regimen: Optional[Any] = None,
        canonical_medications: Optional[List[str]] = None
    ) -> GeminiRegimenAssessment:
        """
        Analyze a complete medication regimen with Gemini, evaluating each pair finding.
        Guarantees that Phase 4 results are never overridden and failure never crashes the pipeline.
        """
        timestamp = datetime.now(timezone.utc).isoformat()

        if not self.is_available():
            telemetry = GeminiTelemetry(
                status=GeminiStatus.DISABLED,
                model_used=self.client.model,
                latency_ms=0.0,
                timestamp=timestamp,
                error_category="GEMINI_NOT_CONFIGURED_OR_DISABLED"
            )
            return GeminiRegimenAssessment(
                telemetry=telemetry,
                overall_consensus=None,
                regimen_agreement=None,
                assessment_source="PHASE4_FALLBACK",
                pair_assessments={},
                regimen_summary="Gemini reasoning unavailable — deterministic Phase 4 result preserved.",
                limitations=["Gemini API key not configured or layer disabled in environment."]
            )

        pair_assessments: Dict[str, GeminiPairAssessment] = {}
        all_agreed = True
        highest_severity = "NO_DOCUMENTED_INTERACTION"
        total_latency = 0.0
        primary_telemetry: Optional[GeminiTelemetry] = None

        severity_rank = {
            "CRITICAL": 4,
            "ADVISORY": 3,
            "REVIEW": 2,
            "REVIEW_REQUIRED": 2,
            "NO_DOCUMENTED_INTERACTION": 1
        }

        for finding in pair_findings:
            pair_input = self._build_pair_input(finding, live_evidence_regimen)
            prompt = build_pair_prompt(pair_input)
            pair_start_t = time.perf_counter()

            try:
                parsed_data, telemetry = self.client.generate_json(prompt)
                total_latency += telemetry.latency_ms
                primary_telemetry = telemetry

                assessment = self._parse_and_validate_assessment(parsed_data, pair_input)
                pair_assessments[finding.pair_id] = assessment

                if not assessment.gemini_agreement:
                    all_agreed = False

                if severity_rank.get(assessment.assessment, 1) > severity_rank.get(highest_severity, 1):
                    highest_severity = assessment.assessment

            except Exception as e:
                pair_elapsed_ms = round((time.perf_counter() - pair_start_t) * 1000, 2)
                err_latency = getattr(e, "latency_ms", 0.0) or pair_elapsed_ms
                total_latency += err_latency
                logger.warning(f"Gemini evaluation failed for pair {finding.pair_id}: {e}")

                status_type = GeminiStatus.API_UNAVAILABLE
                error_msg = str(e)
                if isinstance(e, GeminiTimeoutError) or "timed out" in error_msg.lower():
                    status_type = GeminiStatus.TIMEOUT
                elif isinstance(e, GeminiRateLimitError) or "429" in error_msg:
                    status_type = GeminiStatus.RATE_LIMITED
                elif isinstance(e, GeminiQuotaError) or "quota" in error_msg.lower():
                    status_type = GeminiStatus.QUOTA_EXCEEDED
                elif isinstance(e, GeminiAuthError) or "auth" in error_msg.lower() or "401" in error_msg or "403" in error_msg:
                    status_type = GeminiStatus.AUTH_FAILURE

                fallback_telemetry = GeminiTelemetry(
                    status=status_type,
                    model_used=self.client.model,
                    latency_ms=round(err_latency, 2),
                    timestamp=timestamp,
                    error_category=type(e).__name__,
                    raw_error_message=str(e)
                )
                primary_telemetry = fallback_telemetry

                # Construct safe fallback assessment (Phase 4 preserved, Gemini assessment null)
                decision_val = finding.decision.value if hasattr(finding.decision, "value") else str(finding.decision)
                pair_assessments[finding.pair_id] = GeminiPairAssessment(
                    pair_id=finding.pair_id,
                    drug_a=finding.drug_a_canonical,
                    drug_b=finding.drug_b_canonical,
                    assessment=None,
                    existing_engine_result=decision_val,
                    gemini_agreement=None,
                    assessment_source="PHASE4_FALLBACK",
                    confidence_rating=None,
                    reasoning_summary="Gemini reasoning unavailable — deterministic Phase 4 result preserved.",
                    evidence_used=["Deterministic Phase 4 Engine"],
                    uncertainty="HIGH_API_UNAVAILABLE",
                    pharmacological_mechanism=None,
                    inconsistencies_detected=[],
                    evidence_gaps_identified=[f"Gemini API call failed: {type(e).__name__}"],
                    requires_professional_review=True
                )

        if not primary_telemetry:
            primary_telemetry = GeminiTelemetry(
                status=GeminiStatus.LIVE,
                model_used=self.client.model,
                latency_ms=round(total_latency, 2),
                timestamp=timestamp
            )
        else:
            primary_telemetry.latency_ms = round(total_latency, 2)

        has_fallback = any(p.assessment_source == "PHASE4_FALLBACK" for p in pair_assessments.values())
        if has_fallback:
            regimen_consensus = None
            regimen_agreement = None
            regimen_source = "PHASE4_FALLBACK"
            regimen_summary = "Gemini reasoning unavailable — deterministic Phase 4 result preserved."
        else:
            regimen_consensus = highest_severity
            regimen_agreement = all_agreed
            regimen_source = "GEMINI"
            regimen_summary = (
                f"Multi-agent consensus evaluated {len(pair_assessments)} interaction pairs. "
                f"Consensus status: {highest_severity}. "
                f"Agreement with Phase 4 SafetyEngine: {'100% Concurrence' if all_agreed else 'Disagreement/Inconsistency Detected'}."
            )

        return GeminiRegimenAssessment(
            telemetry=primary_telemetry,
            overall_consensus=regimen_consensus,
            regimen_agreement=regimen_agreement,
            assessment_source=regimen_source,
            pair_assessments=pair_assessments,
            regimen_summary=regimen_summary,
            limitations=[
                "Gemini AI reasoning is an assistive decision-support model and not a prescribing entity.",
                "Clinical confirmation by attending healthcare provider remains mandatory."
            ]
        )

    def _build_pair_input(self, finding: Any, live_ev: Optional[Any] = None) -> GeminiPairInput:
        """Extract structured clinical parameters for an individual finding."""
        decision_val = finding.decision.value if hasattr(finding.decision, "value") else str(finding.decision)
        confidence_val = finding.confidence.value if hasattr(finding.confidence, "value") else str(finding.confidence)
        evidence_status_val = finding.evidence_status.value if hasattr(finding.evidence_status, "value") else str(finding.evidence_status)

        local_ddi_census: Dict[str, Any] = {
            "documented_interaction": evidence_status_val == "KNOWN_DOCUMENTED_INTERACTION",
            "outcomes": getattr(finding, "clinical_evidence", [])
        }

        fda_evidence: List[Dict[str, Any]] = []
        rxnorm_concepts: Dict[str, Any] = {}

        if live_ev and hasattr(live_ev, "pairs") and finding.pair_id in live_ev.pairs:
            pair_live = live_ev.pairs[finding.pair_id]
            if hasattr(pair_live, "fda_evidence_items"):
                for item in pair_live.fda_evidence_items:
                    fda_evidence.append({
                        "source": getattr(item, "source", "FDA_OPENFDA"),
                        "evidence_type": getattr(item, "evidence_type", "DRUG_LABEL"),
                        "title": getattr(item, "title", ""),
                        "summary": getattr(item, "summary", ""),
                        "source_url": getattr(item, "source_url", "")
                    })

        if live_ev and hasattr(live_ev, "identities"):
            for drug_name in (finding.drug_a_canonical, finding.drug_b_canonical):
                drug_lower = drug_name.lower()
                if drug_lower in live_ev.identities:
                    ident = live_ev.identities[drug_lower]
                    rxnorm_concepts[drug_lower] = {
                        "rxcui": getattr(ident, "rxcui", None),
                        "normalized_name": getattr(ident, "normalized_name", None),
                        "ingredient_names": getattr(ident, "ingredient_names", []),
                        "status": getattr(ident, "status", "RESOLVED")
                    }

        return GeminiPairInput(
            pair_id=finding.pair_id,
            drug_a=finding.drug_a_canonical,
            drug_b=finding.drug_b_canonical,
            existing_engine_result=decision_val,
            confidence=confidence_val,
            evidence_status=evidence_status_val,
            model_probability=getattr(finding, "model_probability", None),
            uncertainty_level="LOW" if confidence_val == "HIGH_CONFIDENCE" else "HIGH",
            cold_start=getattr(finding, "model_probability", None) is None,
            local_ddi_census=local_ddi_census,
            fda_label_evidence=fda_evidence,
            rxnorm_concepts=rxnorm_concepts
        )

    def _parse_and_validate_assessment(
        self,
        raw_dict: Dict[str, Any],
        pair_input: GeminiPairInput
    ) -> GeminiPairAssessment:
        """Validate and reconcile Gemini output dictionary against Pydantic schema."""
        assessment_val = str(raw_dict.get("assessment", "REVIEW")).upper()
        if assessment_val not in ("CRITICAL", "ADVISORY", "REVIEW", "NO_DOCUMENTED_INTERACTION"):
            assessment_val = "REVIEW"

        existing_val = pair_input.existing_engine_result
        concurs = bool(assessment_val == existing_val)

        # Build validated Pydantic model
        return GeminiPairAssessment(
            pair_id=pair_input.pair_id,
            drug_a=pair_input.drug_a,
            drug_b=pair_input.drug_b,
            assessment=assessment_val,
            existing_engine_result=existing_val,
            gemini_agreement=concurs,
            assessment_source="GEMINI",
            confidence_rating=raw_dict.get("confidence_rating", GeminiConfidenceRating.MODERATE),
            reasoning_summary=raw_dict.get("reasoning_summary", "Clinical co-administration review evaluated."),
            evidence_used=raw_dict.get("evidence_used", []),
            uncertainty=str(raw_dict.get("uncertainty", "LOW")),
            pharmacological_mechanism=raw_dict.get("pharmacological_mechanism"),
            inconsistencies_detected=raw_dict.get("inconsistencies_detected", []),
            evidence_gaps_identified=raw_dict.get("evidence_gaps_identified", []),
            requires_professional_review=True
        )
