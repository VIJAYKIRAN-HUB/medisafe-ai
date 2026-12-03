"""
MediSafe AI — Duplicate Medication & Class Duplication Checker
Module: src/safety/duplicate_checker.py

Detects:
1. Exact duplicate normalized drugs (e.g., repeated entries with casing or spacing differences).
2. Potential duplicate entries sharing the same active ingredient (PubChem CID equivalence).
3. Same-class therapeutic combinations (shared ATC Level 4 or Level 3 classes).

Safety Principle:
- Same-class medications are NOT automatically declared unsafe; they may represent intended dual therapy.
- Generates evidence-backed clinical review recommendations rather than autonomous prescribing overrides.
"""

from typing import List, Dict, Set, Tuple
from collections import defaultdict

from src.safety.schemas import (
    DuplicateFinding,
    DuplicateType,
    NormalizedDrug
)

# Common ATC class descriptions for clear clinical explanations
ATC_CLASS_DESCRIPTIONS: Dict[str, str] = {
    "A02BC": "Proton pump inhibitors (acid suppression)",
    "A10BA": "Biguanides (blood glucose lowering)",
    "B01AA": "Vitamin K antagonists (oral anticoagulants)",
    "B01AC": "Platelet aggregation inhibitors",
    "B01AF": "Direct factor Xa inhibitors (oral anticoagulants)",
    "C03CA": "Sulfonamide loop diuretics",
    "C07AA": "Beta blocking agents, non-selective",
    "C07AB": "Beta blocking agents, selective",
    "C08CA": "Dihydropyridine calcium channel blockers",
    "C09AA": "ACE inhibitors, plain (renin-angiotensin system)",
    "C09CA": "Angiotensin II receptor blockers (ARBs)",
    "C10AA": "HMG CoA reductase inhibitors (statins)",
    "J01CA": "Penicillins with extended spectrum",
    "J01FA": "Macrolides",
    "J01MA": "Fluoroquinolones",
    "M01AE": "Propionic acid derivatives (NSAIDs)",
    "M01AB": "Acetic acid derivatives (NSAIDs)",
    "N02BE": "Anilides (acetaminophen / paracetamol)",
    "N02AA": "Natural opium alkaloids (opioid analgesics)",
    "N02AX": "Other opioids (e.g. tramadol)",
    "N05BA": "Benzodiazepine derivatives (anxiolytics)",
    "N06AB": "Selective serotonin reuptake inhibitors (SSRIs)",
    "N06AX": "Other antidepressants (e.g. duloxetine, bupropion, venlafaxine)"
}


class DuplicateChecker:
    """
    Evaluates a list of normalized medications for duplication and therapeutic class overlap.
    """

    def check_duplicates(self, drugs: List[NormalizedDrug]) -> List[DuplicateFinding]:
        """
        Scan a list of normalized medications for exact duplicates, identical active ingredients,
        and shared therapeutic drug classes.
        """
        findings: List[DuplicateFinding] = []
        n = len(drugs)
        if n < 2:
            return findings

        seen_pairs: Set[Tuple[int, int]] = set()

        # 1. Exact Duplicate Canonical Check
        canonical_indices: Dict[str, List[int]] = defaultdict(list)
        for idx, d in enumerate(drugs):
            canonical_indices[d.canonical_name].append(idx)

        for canon, indices in canonical_indices.items():
            if len(indices) > 1:
                for i in range(len(indices)):
                    for j in range(i + 1, len(indices)):
                        idx1, idx2 = indices[i], indices[j]
                        pair_key = (min(idx1, idx2), max(idx1, idx2))
                        seen_pairs.add(pair_key)
                        d1 = drugs[idx1]
                        d2 = drugs[idx2]
                        findings.append(DuplicateFinding(
                            duplicate_type=DuplicateType.EXACT_DUPLICATE,
                            drug_a=d1.raw_name,
                            drug_b=d2.raw_name,
                            clinical_description=(
                                f"Medication '{d1.display_name}' appears multiple times in the medication list "
                                f"(entered as '{d1.raw_name}' and '{d2.raw_name}')."
                            ),
                            review_recommendation="Review medication list to eliminate accidental duplicate administration."
                        ))

        # 2. Same Active Ingredient (Shared PubChem CID) & Same Therapeutic Class (ATC)
        for i in range(n):
            for j in range(i + 1, n):
                if (i, j) in seen_pairs:
                    continue

                d1 = drugs[i]
                d2 = drugs[j]

                # Check shared PubChem CID (chemical equivalence / salt / brand-generic)
                if (
                    d1.pubchem_cid
                    and d2.pubchem_cid
                    and d1.pubchem_cid == d2.pubchem_cid
                    and d1.canonical_name != d2.canonical_name
                ):
                    seen_pairs.add((i, j))
                    findings.append(DuplicateFinding(
                        duplicate_type=DuplicateType.SAME_ACTIVE_INGREDIENT,
                        drug_a=d1.raw_name,
                        drug_b=d2.raw_name,
                        clinical_description=(
                            f"'{d1.display_name}' and '{d2.display_name}' share the exact same active chemical "
                            f"compound (PubChem CID: {d1.pubchem_cid})."
                        ),
                        review_recommendation=(
                            "Confirm whether brand and generic or two different formulations were co-prescribed intentionally."
                        )
                    ))
                    continue

                # Check shared ATC Level 4 (5-character chemical/therapeutic class)
                l4_1 = {c[:5] for c in d1.atc_codes if len(c) >= 5}
                l4_2 = {c[:5] for c in d2.atc_codes if len(c) >= 5}
                shared_l4 = l4_1 & l4_2

                if shared_l4:
                    seen_pairs.add((i, j))
                    code = sorted(list(shared_l4))[0]
                    desc = ATC_CLASS_DESCRIPTIONS.get(code, f"ATC class {code}")
                    findings.append(DuplicateFinding(
                        duplicate_type=DuplicateType.SAME_THERAPEUTIC_CLASS,
                        drug_a=d1.raw_name,
                        drug_b=d2.raw_name,
                        atc_code=code,
                        clinical_description=(
                            f"'{d1.display_name}' and '{d2.display_name}' both belong to the same therapeutic class: "
                            f"{desc} (ATC: {code})."
                        ),
                        review_recommendation=(
                            "Evaluate for therapeutic duplication. Dual prescribing within this class may increase "
                            "adverse effect risk unless clinically indicated as combination therapy."
                        )
                    ))
                    continue

                # Check shared ATC Level 3 (4-character pharmacological subgroup)
                l3_1 = {c[:4] for c in d1.atc_codes if len(c) >= 4}
                l3_2 = {c[:4] for c in d2.atc_codes if len(c) >= 4}
                shared_l3 = l3_1 & l3_2

                if shared_l3:
                    seen_pairs.add((i, j))
                    code = sorted(list(shared_l3))[0]
                    findings.append(DuplicateFinding(
                        duplicate_type=DuplicateType.SAME_THERAPEUTIC_CLASS,
                        drug_a=d1.raw_name,
                        drug_b=d2.raw_name,
                        atc_code=code,
                        clinical_description=(
                            f"'{d1.display_name}' and '{d2.display_name}' belong to the same pharmacological subgroup (ATC: {code})."
                        ),
                        review_recommendation=(
                            "Assess for potential cumulative pharmacological effects or overlapping mechanisms."
                        )
                    ))

        return findings
