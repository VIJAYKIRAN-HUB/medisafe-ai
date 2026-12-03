"""
MediSafe AI — Medication Candidate Extractor
Module: src/ocr/medication_extractor.py

Converts raw OCR segments into structured MedicationCandidate entities.
Rules:
1. Extract candidate medication text, strength, and frequency strictly when visibly present.
2. If strength or frequency is not explicitly present, set to None (never infer).
3. If text lacks a candidate drug name (e.g., '5 mg once daily'), set candidate_drug = None, requires_review = True.
4. Filter out non-medication administrative text (headers, doctor names, clinics, phone/fax, dates).
5. Group spatially related OCR segments when layout geometry supports it.
6. Strictly preserve provenance: raw_text, page_number, bounding_box, OCR confidence.
7. STRICT SAFETY INVARIANT: ZERO drug normalization or typo substitution in this phase.
   'Warfarln' must remain 'Warfarln' without silent correction.
"""

import re
import uuid
from typing import List, Optional, Tuple, Set
from dataclasses import replace

from src.ocr.schemas import (
    BoundingBox,
    OCRSegment,
    MedicationCandidate,
    ResolutionStatus
)

# ---------------------------------------------------------------------------
# Regular Expressions for Strength and Frequency Extraction
# ---------------------------------------------------------------------------

# Matches common explicit pharmaceutical strengths (e.g., "5 mg", "200 mg", "20 mg/mL", "100 mcg", "1000 IU")
STRENGTH_PATTERN = re.compile(
    r"\b(\d+(?:\.\d+)?\s*(?:mg/5ml|mg/ml|mcg/ml|mg|mcg|ug|g|ml|l|iu|units|meq|%))\b",
    re.IGNORECASE
)

# Matches explicit pharmaceutical dosage frequencies
FREQUENCY_PATTERN = re.compile(
    r"\b("
    r"once\s+daily|"
    r"twice\s+daily|"
    r"three\s+times\s+daily|"
    r"four\s+times\s+daily|"
    r"every\s+\d+(?:\s*(?:to|-)\s*\d+)?\s*hours?|"
    r"at\s+bedtime|"
    r"before\s+meals|"
    r"after\s+meals|"
    r"with\s+food|"
    r"as\s+needed|"
    r"q\s*\d+\s*h|"
    r"q\.?d\.?|"
    r"b\.?i\.?d\.?|"
    r"t\.?i\.?d\.?|"
    r"q\.?i\.?d\.?|"
    r"bid|"
    r"tid|"
    r"qid|"
    r"prn|"
    r"od"
    r")\b",
    re.IGNORECASE
)

# Patterns identifying administrative, header, and non-medication text
NON_MED_HEADER_PATTERNS = [
    re.compile(r"\b(?:rx\s+prescription|prescription\s+order|prescription|\brx\b)\b", re.IGNORECASE),
    re.compile(r"\b(?:hospital|clinic|medical\s+center|health\s+system|pharmacy)\b", re.IGNORECASE),
    re.compile(r"\b(?:dr\.|doctor|physician|prescriber|provider|npi|dea|\bmd\b|\bdo\b)\b", re.IGNORECASE),
    re.compile(r"\b(?:patient|patient\s+name|dob|date\s+of\s+birth|age|sex|gender)\b", re.IGNORECASE),
    re.compile(r"\b(?:address|phone|tel|telephone|fax|email|suite|street|ave|road|zip)\b", re.IGNORECASE),
    re.compile(r"\b(?:date|order\s+date|signature|refill|refills|dispense|quantity|qty)\b", re.IGNORECASE),
    re.compile(r"\b(?:diagnosis|icd-10|icd-9|indications?)\b", re.IGNORECASE),
    re.compile(r"^\s*[\d\s\-_/.:,;()#*]+\s*$", re.IGNORECASE),  # Pure numbers, dates, punctuation
]


def is_non_medication_text(text: str) -> bool:
    """
    Identify obvious non-medication text (headers, doctor names, clinics, phone/fax, dates).
    """
    cleaned = text.strip()
    if not cleaned:
        return True

    # If text matches known header/metadata patterns
    for pat in NON_MED_HEADER_PATTERNS:
        if pat.search(cleaned):
            # Check if it also contains a clear strength (e.g., "Refill: Warfarin 5 mg" -> keep for candidate extraction)
            if not STRENGTH_PATTERN.search(cleaned):
                return True

    return False


def parse_medication_line(text: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Parse a text line into (candidate_drug, strength, frequency).
    Preserves exact source wording without transformation.
    """
    cleaned = text.strip()
    if not cleaned:
        return None, None, None

    # 1. Extract Strength
    strength = None
    m_str = STRENGTH_PATTERN.search(cleaned)
    if m_str:
        strength = m_str.group(1).strip()

    # 2. Extract Frequency
    frequency = None
    m_freq = FREQUENCY_PATTERN.search(cleaned)
    if m_freq:
        frequency = m_freq.group(1).strip()

    # 3. Extract Candidate Drug Name by subtracting strength and frequency
    working = cleaned
    if strength:
        working = re.sub(re.escape(strength), " ", working, flags=re.IGNORECASE)
    if frequency:
        working = re.sub(re.escape(frequency), " ", working, flags=re.IGNORECASE)

    # Clean residual punctuation, numbers, and whitespace
    working = re.sub(r"^[^\w]+|[^\w]+$", "", working)  # Strip leading/trailing non-alphanumeric
    working = re.sub(r"\s+", " ", working).strip()

    # Filter out common residual instruction verbs or numbers if any
    filtered_tokens = []
    stopwords = {"take", "tab", "tabs", "tablet", "tablets", "cap", "caps", "capsule", "capsules", "po", "by", "mouth", "daily"}
    for tok in working.split():
        if tok.lower() not in stopwords and not tok.isdigit():
            filtered_tokens.append(tok)

    candidate_drug = " ".join(filtered_tokens).strip() if filtered_tokens else None

    return candidate_drug, strength, frequency


def can_group_segments(seg1: OCRSegment, seg2: OCRSegment) -> bool:
    """
    Determine if two OCR segments are spatially related and should be grouped.
    Criteria:
    - Same page.
    - Both possess valid bounding boxes.
    - Case A (Same horizontal line): High vertical overlap and small horizontal gap.
    - Case B (Consecutive lines):
        * Seg1 does NOT have a strength or frequency (it is a bare drug name).
        * Seg2 contains strength or frequency (it is a dosage/schedule continuation).
        * Small vertical gap and left-aligned horizontal position.
    """
    if seg1.page_number != seg2.page_number:
        return False

    b1, b2 = seg1.bbox, seg2.bbox
    if b1 is None or b2 is None:
        return False

    h1 = b1.y_max - b1.y_min
    h2 = b2.y_max - b2.y_min
    avg_h = (h1 + h2) / 2.0 if (h1 + h2) > 0 else 1.0

    # Vertical overlap
    overlap_y = max(0.0, min(b1.y_max, b2.y_max) - max(b1.y_min, b2.y_min))

    # Case A: Same horizontal line
    if overlap_y > 0.5 * min(h1, h2):
        horiz_gap = b2.x_min - b1.x_max
        if 0.0 <= horiz_gap <= 3.0 * avg_h:
            return True

    # Case B: Consecutive lines in same entry block (only if seg1 does NOT already have a strength/frequency)
    seg1_has_dose = bool(STRENGTH_PATTERN.search(seg1.text) or FREQUENCY_PATTERN.search(seg1.text))
    seg2_has_dose = bool(STRENGTH_PATTERN.search(seg2.text) or FREQUENCY_PATTERN.search(seg2.text))

    if not seg1_has_dose and seg2_has_dose:
        vert_gap = b2.y_min - b1.y_max
        if 0.0 <= vert_gap <= 1.5 * avg_h:
            # Check horizontal left-alignment
            if abs(b1.x_min - b2.x_min) <= 2.5 * avg_h:
                return True

    return False


def merge_segment_group(group: List[OCRSegment]) -> Tuple[str, Optional[BoundingBox], Optional[float], int]:
    """
    Merge a group of spatially related OCR segments into combined text, bounding box, and confidence.
    """
    raw_text = " ".join(s.text.strip() for s in group if s.text.strip())
    page_number = group[0].page_number

    # Merge bounding boxes
    bboxes = [s.bbox for s in group if s.bbox is not None]
    merged_bbox = None
    if bboxes:
        merged_bbox = BoundingBox(
            x_min=min(b.x_min for b in bboxes),
            y_min=min(b.y_min for b in bboxes),
            x_max=max(b.x_max for b in bboxes),
            y_max=max(b.y_max for b in bboxes)
        )

    # Average OCR confidence
    confs = [s.ocr_confidence for s in group if s.ocr_confidence is not None]
    avg_conf = sum(confs) / len(confs) if confs else None

    return raw_text, merged_bbox, avg_conf, page_number


class MedicationExtractor:
    """
    Extracts candidate medication entries from raw OCR segments.
    """

    def __init__(self, enable_spatial_grouping: bool = True):
        self.enable_spatial_grouping = enable_spatial_grouping

    def extract_candidates(self, ocr_segments: List[OCRSegment]) -> List[MedicationCandidate]:
        """
        Extract structured MedicationCandidate objects from input OCR segments.
        """
        if not ocr_segments:
            return []

        # 1. Filter out empty segments and obvious non-medication text/headers
        valid_segments = [
            s for s in ocr_segments
            if s.text and s.text.strip() and not is_non_medication_text(s.text)
        ]
        if not valid_segments:
            return []

        # 2. Spatial Grouping
        grouped_items: List[Tuple[str, Optional[BoundingBox], Optional[float], int]] = []

        if self.enable_spatial_grouping:
            # Sort segments: by page, then y_min, then x_min
            def sort_key(s: OCRSegment):
                y = s.bbox.y_min if s.bbox else 0.0
                x = s.bbox.x_min if s.bbox else 0.0
                return (s.page_number, y, x)

            sorted_segs = sorted(valid_segments, key=sort_key)

            current_group: List[OCRSegment] = []
            for seg in sorted_segs:
                if not current_group:
                    current_group.append(seg)
                else:
                    if can_group_segments(current_group[-1], seg):
                        current_group.append(seg)
                    else:
                        grouped_items.append(merge_segment_group(current_group))
                        current_group = [seg]

            if current_group:
                grouped_items.append(merge_segment_group(current_group))
        else:
            for seg in valid_segments:
                grouped_items.append((
                    seg.text.strip(),
                    seg.bbox,
                    seg.ocr_confidence,
                    seg.page_number
                ))

        # 3. Parse candidates and enforce conservative safety rules
        candidates: List[MedicationCandidate] = []

        for idx, (raw_text, bbox, ocr_conf, page_num) in enumerate(grouped_items):
            # Check if obvious non-medication text
            if is_non_medication_text(raw_text):
                continue

            cand_drug, strength, frequency = parse_medication_line(raw_text)

            # If no candidate drug, strength, or frequency could be extracted, skip
            if not cand_drug and not strength and not frequency:
                continue

            # Determine review requirement
            if not cand_drug:
                requires_review = True
                review_reason = "No candidate medication name found; only strength or frequency detected."
            else:
                # In Phase 5.3, all extracted candidates remain UNRESOLVED until Phase 5.4 normalization
                requires_review = True
                review_reason = "Raw extracted candidate; requires Phase 5.4 master ontology normalization."

            cand_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"medisafe://candidate/{page_num}/{idx}/{raw_text}"))
            candidate = MedicationCandidate(
                candidate_id=cand_id,
                raw_text=raw_text,
                candidate_drug=cand_drug,
                strength=strength,
                frequency=frequency,
                source_page=page_num,
                source_bbox=bbox,
                ocr_confidence=ocr_conf,
                resolution_confidence=None,  # Not manufactured in this phase
                resolution_status=ResolutionStatus.UNRESOLVED,  # Strictly UNRESOLVED in Phase 5.3
                canonical_name=None,  # No normalization in Phase 5.3
                display_name=None,
                requires_review=requires_review,
                review_reason=review_reason
            )
            candidates.append(candidate)

        return candidates
