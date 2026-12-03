"""
MediSafe AI — RxNorm Enrichment Service
Module: src/integrations/rxnorm/service.py

Orchestrates NLM RxNorm concept lookups, caching, active ingredient extraction,
and graceful degradation during network outages.
"""

from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
import logging

from sqlalchemy.orm import Session

from src.integrations.rxnorm.client import RxNormClient
from src.integrations.rxnorm.cache import RxNormCache
from src.integrations.rxnorm.schemas import (
    RxNormMedication,
    RxNormResolutionStatus,
    RxNormCandidate
)
from src.integrations.rxnorm.exceptions import (
    RxNormRateLimitError,
    RxNormTimeoutError,
    RxNormConnectionError,
    RxNormError
)

logger = logging.getLogger("medisafe.integrations.rxnorm.service")


class RxNormService:
    """
    High-level service for medication concept normalization via NLM RxNorm.
    """

    def __init__(
        self,
        client: Optional[RxNormClient] = None,
        db: Optional[Session] = None
    ):
        self.client = client or RxNormClient()
        self.cache = RxNormCache(db=db)

    def resolve_medication(
        self,
        drug_name: str,
        force_refresh: bool = False
    ) -> RxNormMedication:
        """
        Normalize medication name against NLM RxNorm.
        Guarantees non-blocking execution: external outages fall back safely.
        """
        clean_name = drug_name.strip()
        now_iso = datetime.now(timezone.utc).isoformat()

        if not clean_name:
            return RxNormMedication(
                input_name="",
                retrieved_at=now_iso,
                resolution_status=RxNormResolutionStatus.UNRESOLVED,
                confidence=0.0
            )

        # 1. Check PostgreSQL cache
        cached_med, is_stale = self.cache.get(clean_name)
        if cached_med and not is_stale and not force_refresh:
            logger.info(f"RxNorm cache hit for '{clean_name}' (status: {cached_med.resolution_status.value})")
            return cached_med

        stale_fallback = cached_med if cached_med else None

        # 2. Query external NLM RxNorm API
        try:
            # 2a. Attempt exact name lookup
            exact_rxcui = self.client.find_rxcui_by_name(clean_name)
            if exact_rxcui:
                props = self.client.get_rxcui_properties(exact_rxcui)
                ingredients = self.client.get_related_ingredients(exact_rxcui)
                ing_names = [i["name"] for i in ingredients if "name" in i]

                tty = props.get("tty")
                norm_name = props.get("name", clean_name)
                if not ing_names and tty in ("IN", "PIN"):
                    ing_names = [norm_name]

                med = RxNormMedication(
                    input_name=clean_name,
                    rxcui=exact_rxcui,
                    normalized_name=norm_name,
                    ingredient_names=ing_names,
                    tty=tty,
                    source="NLM_RXNORM",
                    retrieved_at=now_iso,
                    resolution_status=RxNormResolutionStatus.RESOLVED,
                    confidence=1.0,
                    candidates=[
                        RxNormCandidate(
                            rxcui=exact_rxcui,
                            name=norm_name,
                            score=1.0,
                            tty=tty
                        )
                    ]
                )
                self.cache.set(clean_name, med)
                return med

            # 2b. Attempt approximate matching
            approx_entries = self.client.get_approximate_match(clean_name, max_entries=5)
            if approx_entries:
                candidates_list: List[RxNormCandidate] = []
                for entry in approx_entries:
                    cui = str(entry.get("rxcui", "")).strip()
                    if not cui:
                        continue
                    sc_raw = entry.get("score", 0)
                    try:
                        sc = float(sc_raw) / 100.0 if float(sc_raw) > 1.0 else float(sc_raw)
                    except (ValueError, TypeError):
                        sc = 0.5
                    
                    props = self.client.get_rxcui_properties(cui)
                    c_name = props.get("name", clean_name)
                    c_tty = props.get("tty")

                    candidates_list.append(RxNormCandidate(
                        rxcui=cui,
                        name=c_name,
                        score=round(sc, 3),
                        tty=c_tty,
                        rank=str(entry.get("rank", ""))
                    ))

                if candidates_list:
                    # Sort candidates by score descending
                    candidates_list.sort(key=lambda c: c.score or 0.0, reverse=True)
                    top = candidates_list[0]
                    top_score = top.score or 0.0

                    # Check for ambiguity
                    is_ambiguous = False
                    if len(candidates_list) > 1:
                        second = candidates_list[1]
                        second_score = second.score or 0.0
                        if top_score - second_score < 0.10 and top_score > 0.5:
                            is_ambiguous = True

                    if is_ambiguous:
                        med = RxNormMedication(
                            input_name=clean_name,
                            rxcui=top.rxcui,
                            normalized_name=top.name,
                            ingredient_names=[],
                            tty=top.tty,
                            source="NLM_RXNORM",
                            retrieved_at=now_iso,
                            resolution_status=RxNormResolutionStatus.AMBIGUOUS,
                            confidence=round(top_score, 3),
                            candidates=candidates_list
                        )
                        self.cache.set(clean_name, med)
                        return med
                    elif top_score >= 0.70:
                        # High confidence single candidate
                        ingredients = self.client.get_related_ingredients(top.rxcui)
                        ing_names = [i["name"] for i in ingredients if "name" in i]
                        if not ing_names and top.tty in ("IN", "PIN"):
                            ing_names = [top.name]

                        med = RxNormMedication(
                            input_name=clean_name,
                            rxcui=top.rxcui,
                            normalized_name=top.name,
                            ingredient_names=ing_names,
                            tty=top.tty,
                            source="NLM_RXNORM",
                            retrieved_at=now_iso,
                            resolution_status=RxNormResolutionStatus.RESOLVED,
                            confidence=round(top_score, 3),
                            candidates=candidates_list
                        )
                        self.cache.set(clean_name, med)
                        return med

            # 2c. Unresolved entity
            med = RxNormMedication(
                input_name=clean_name,
                retrieved_at=now_iso,
                resolution_status=RxNormResolutionStatus.UNRESOLVED,
                confidence=0.0,
                candidates=[]
            )
            self.cache.set(clean_name, med)
            return med

        except RxNormRateLimitError as rle:
            logger.warning(f"RxNorm rate limited for '{clean_name}': {rle}")
            if stale_fallback:
                stale_fallback.stale = True
                stale_fallback.live_refresh_failed = True
                return stale_fallback
            return RxNormMedication(
                input_name=clean_name,
                retrieved_at=now_iso,
                resolution_status=RxNormResolutionStatus.RATE_LIMITED,
                confidence=0.0,
                live_refresh_failed=True
            )
        except (RxNormTimeoutError, RxNormConnectionError, RxNormError, Exception) as api_err:
            logger.warning(f"RxNorm API call failed for '{clean_name}': {api_err}")
            if stale_fallback:
                stale_fallback.stale = True
                stale_fallback.live_refresh_failed = True
                return stale_fallback
            return RxNormMedication(
                input_name=clean_name,
                retrieved_at=now_iso,
                resolution_status=RxNormResolutionStatus.API_UNAVAILABLE,
                confidence=0.0,
                live_refresh_failed=True
            )
