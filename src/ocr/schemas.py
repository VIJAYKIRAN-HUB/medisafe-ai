"""
MediSafe AI — Prescription Input & OCR Extraction Schemas
Module: src/ocr/schemas.py

Defines formal, type-safe data contracts for:
1. Prescription inputs (Manual medication list, Image files, PDF files)
2. Structured OCR tokens & spatial segments (BoundingBox, OCRSegment)
3. Medication candidate extractions (MedicationCandidate with dual confidence)
4. Aggregate extraction responses (ExtractionResult)
5. Structured human review objects for unresolved/ambiguous entities

CLINICAL SAFETY BOUNDARIES:
- The input layer is strictly an extraction & normalization system, NOT a clinical prescriber.
- Absolutely NO diagnosis, treatment recommendations, dosage changes, or autonomous prescriptions.
- Ambiguous or low-confidence extractions MUST NEVER be silently converted into resolved drugs.
- Original raw extracted text and spatial bounding boxes are strictly preserved for human verification.
- Zero unnecessary patient-identifying information (PII) is stored or logged.
"""

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, timezone
import uuid
import re


class InputType(str, Enum):
    """Supported prescription ingestion formats."""
    MANUAL_LIST = "MANUAL_LIST"
    IMAGE = "IMAGE"
    PDF = "PDF"


class ResolutionStatus(str, Enum):
    """Drug name resolution statuses against master ontology."""
    RESOLVED = "RESOLVED"
    AMBIGUOUS = "AMBIGUOUS"
    UNRESOLVED = "UNRESOLVED"
    INVALID = "INVALID"


class ProcessingStatus(str, Enum):
    """Lifecycle status of the document extraction pipeline."""
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    SUCCESS = "SUCCESS"
    PARTIAL_SUCCESS = "PARTIAL_SUCCESS"
    FAILED = "FAILED"


class ExtractionSourceType(str, Enum):
    """Method by which textual tokens were extracted."""
    DIGITAL_PDF_TEXT = "DIGITAL_PDF_TEXT"
    SCANNED_PDF_OCR = "SCANNED_PDF_OCR"
    IMAGE_OCR = "IMAGE_OCR"
    MANUAL_ENTRY = "MANUAL_ENTRY"


@dataclass
class BoundingBox:
    """
    Normalized or pixel spatial bounding box coordinates for extracted tokens.
    Coordinates represent [x_min, y_min, x_max, y_max].
    Optional polygon captures 4-point rotated bounding boxes from EasyOCR:
    [[x1, y1], [x2, y2], [x3, y3], [x4, y4]].
    """
    x_min: float
    y_min: float
    x_max: float
    y_max: float
    polygon: Optional[List[List[float]]] = None

    def __post_init__(self):
        if self.x_min > self.x_max or self.y_min > self.y_max:
            raise ValueError(
                f"Invalid bounding box coordinates: x_min ({self.x_min}) > x_max ({self.x_max}) "
                f"or y_min ({self.y_min}) > y_max ({self.y_max})."
            )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BoundingBox":
        return cls(
            x_min=float(data["x_min"]),
            y_min=float(data["y_min"]),
            x_max=float(data["x_max"]),
            y_max=float(data["y_max"]),
            polygon=data.get("polygon")
        )

    @classmethod
    def from_easyocr_polygon(cls, poly: List[List[Union[int, float]]]) -> "BoundingBox":
        """Construct from EasyOCR 4-point polygon [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]."""
        if len(poly) != 4:
            raise ValueError(f"EasyOCR polygon must contain exactly 4 points, got {len(poly)}.")
        xs = [float(pt[0]) for pt in poly]
        ys = [float(pt[1]) for pt in poly]
        float_poly = [[float(pt[0]), float(pt[1])] for pt in poly]
        return cls(
            x_min=min(xs),
            y_min=min(ys),
            x_max=max(xs),
            y_max=max(ys),
            polygon=float_poly
        )


@dataclass
class OCRSegment:
    """
    Fine-grained extracted text token or line segment from OCR or digital PDF layer.
    Preserves text, confidence, page number, spatial location, and extraction source.
    """
    text: str
    ocr_confidence: Optional[float] = None
    page_number: int = 1
    bbox: Optional[BoundingBox] = None
    source_info: Optional[str] = None
    segment_id: str = field(default="")

    def __post_init__(self):
        if not isinstance(self.text, str):
            raise TypeError(f"OCRSegment.text must be a string, got {type(self.text)}.")
        if self.page_number < 1:
            raise ValueError(f"Page number must be >= 1, got {self.page_number}.")
        if self.ocr_confidence is not None:
            if not (0.0 <= self.ocr_confidence <= 1.0):
                raise ValueError(
                    f"OCR confidence must be between 0.0 and 1.0, got {self.ocr_confidence}."
                )
        if not self.segment_id:
            key = f"{self.page_number}:{self.text}"
            self.segment_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"medisafe://segment/{key}"))

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        if self.bbox is not None:
            d["bbox"] = self.bbox.to_dict()
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "OCRSegment":
        bbox_data = data.get("bbox")
        bbox_obj = BoundingBox.from_dict(bbox_data) if bbox_data else None
        return cls(
            text=str(data["text"]),
            ocr_confidence=float(data["ocr_confidence"]) if data.get("ocr_confidence") is not None else None,
            page_number=int(data.get("page_number", 1)),
            bbox=bbox_obj,
            source_info=data.get("source_info"),
            segment_id=str(data.get("segment_id", str(uuid.uuid4())))
        )


@dataclass
class MedicationCandidate:
    """
    Parsed medication candidate extracted from prescription text.
    Maintains strict separation between:
    - ocr_confidence: extraction quality (e.g. 0.94)
    - resolution_confidence: catalog matching certainty (e.g. 1.0 for exact, 0.70 for alias/fuzzy)
    - resolution_status: RESOLVED, AMBIGUOUS, UNRESOLVED, INVALID
    """
    raw_text: str
    candidate_drug: Optional[str] = None
    candidate_id: str = field(default="")
    strength: Optional[str] = None
    frequency: Optional[str] = None
    source_page: Optional[int] = 1
    source_bbox: Optional[BoundingBox] = None
    ocr_confidence: Optional[float] = None
    resolution_confidence: Optional[float] = None
    resolution_status: ResolutionStatus = ResolutionStatus.UNRESOLVED
    canonical_name: Optional[str] = None
    display_name: Optional[str] = None
    pubchem_cid: Optional[str] = None
    atc_codes: List[str] = field(default_factory=list)
    requires_review: bool = True
    review_reason: Optional[str] = None
    possible_matches: List[str] = field(default_factory=list)

    def __post_init__(self):
        if not self.raw_text or not self.raw_text.strip():
            raise ValueError("MedicationCandidate.raw_text cannot be empty.")
        if not self.candidate_id:
            key = f"{self.source_page or 1}:{self.candidate_drug or ''}:{self.raw_text}"
            self.candidate_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"medisafe://candidate/{key}"))
        if self.candidate_drug is not None:
            if not self.candidate_drug.strip():
                raise ValueError("MedicationCandidate.candidate_drug cannot be an empty whitespace string. Use None if no drug name is detected.")
        else:
            if self.resolution_status == ResolutionStatus.RESOLVED:
                raise ValueError("MedicationCandidate.candidate_drug cannot be None for RESOLVED status.")

        if not isinstance(self.resolution_status, ResolutionStatus):
            if isinstance(self.resolution_status, str):
                self.resolution_status = ResolutionStatus(self.resolution_status)
            else:
                raise TypeError(
                    f"resolution_status must be a ResolutionStatus enum, got {type(self.resolution_status)}."
                )

        # Invariant: If not RESOLVED, requires_review MUST be True
        if self.resolution_status != ResolutionStatus.RESOLVED:
            self.requires_review = True
            if not self.review_reason:
                self.review_reason = f"Medication marked as {self.resolution_status.value} requires clinician verification."
        else:
            # Resolved medication
            self.requires_review = False
            self.review_reason = None

        if self.ocr_confidence is not None and not (0.0 <= self.ocr_confidence <= 1.0):
            raise ValueError(f"ocr_confidence must be between 0.0 and 1.0, got {self.ocr_confidence}.")
        if self.resolution_confidence is not None and not (0.0 <= self.resolution_confidence <= 1.0):
            raise ValueError(f"resolution_confidence must be between 0.0 and 1.0, got {self.resolution_confidence}.")

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["resolution_status"] = self.resolution_status.value
        if self.source_bbox:
            d["source_bbox"] = self.source_bbox.to_dict()
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MedicationCandidate":
        bbox_data = data.get("source_bbox")
        bbox_obj = BoundingBox.from_dict(bbox_data) if bbox_data else None
        status = ResolutionStatus(data.get("resolution_status", ResolutionStatus.UNRESOLVED.value))
        cdrug = data.get("candidate_drug")
        return cls(
            candidate_id=str(data.get("candidate_id", str(uuid.uuid4()))),
            raw_text=str(data["raw_text"]),
            candidate_drug=str(cdrug) if cdrug is not None else None,
            strength=data.get("strength"),
            frequency=data.get("frequency"),
            source_page=int(data.get("source_page", 1)) if data.get("source_page") is not None else None,
            source_bbox=bbox_obj,
            ocr_confidence=float(data["ocr_confidence"]) if data.get("ocr_confidence") is not None else None,
            resolution_confidence=float(data["resolution_confidence"]) if data.get("resolution_confidence") is not None else None,
            resolution_status=status,
            canonical_name=data.get("canonical_name"),
            display_name=data.get("display_name"),
            pubchem_cid=data.get("pubchem_cid"),
            atc_codes=list(data.get("atc_codes", [])),
            requires_review=bool(data.get("requires_review", True)),
            review_reason=data.get("review_reason"),
            possible_matches=list(data.get("possible_matches", []))
        )


@dataclass
class PrescriptionInput:
    """
    Formal input contract for prescription ingestion.
    Supports Manual Lists, Image Files, and PDF documents.
    Captures non-PII metadata, file properties, and processing status.
    """
    input_type: InputType
    input_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    filename: Optional[str] = None
    file_bytes_sha256: Optional[str] = None
    file_path: Optional[str] = None
    manual_medications: Optional[List[str]] = None
    source_metadata: Dict[str, Any] = field(default_factory=dict)
    status: ProcessingStatus = ProcessingStatus.PENDING
    created_at_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def __post_init__(self):
        if not isinstance(self.input_type, InputType):
            if isinstance(self.input_type, str):
                self.input_type = InputType(self.input_type)
            else:
                raise TypeError(f"input_type must be an InputType enum, got {type(self.input_type)}.")

        if not isinstance(self.status, ProcessingStatus):
            if isinstance(self.status, str):
                self.status = ProcessingStatus(self.status)
            else:
                raise TypeError(f"status must be a ProcessingStatus enum, got {type(self.status)}.")

        # Type-specific validation
        if self.input_type == InputType.MANUAL_LIST:
            if self.manual_medications is None or not isinstance(self.manual_medications, list):
                raise ValueError("manual_medications list is required when input_type is MANUAL_LIST.")
            if len(self.manual_medications) == 0:
                raise ValueError("manual_medications cannot be empty for MANUAL_LIST input.")
            # Verify not all whitespace
            cleaned = [m.strip() for m in self.manual_medications if isinstance(m, str) and m.strip()]
            if len(cleaned) == 0:
                raise ValueError("manual_medications cannot contain only whitespace/empty strings.")

        elif self.input_type in (InputType.IMAGE, InputType.PDF):
            if not self.filename and not self.file_path:
                raise ValueError(
                    f"Either filename or file_path must be specified for {self.input_type.value} input."
                )

        # Safety Check: Privacy & PII guard
        prohibited_pii_keys = {"patient_name", "ssn", "date_of_birth", "dob", "patient_address", "phone_number"}
        meta_keys_lower = {k.lower() for k in self.source_metadata.keys()}
        found_pii = meta_keys_lower.intersection(prohibited_pii_keys)
        if found_pii:
            raise ValueError(
                f"Security violation: Prohibited PII metadata keys detected in PrescriptionInput: {found_pii}."
            )

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["input_type"] = self.input_type.value
        d["status"] = self.status.value
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PrescriptionInput":
        itype = InputType(data["input_type"])
        status = ProcessingStatus(data.get("status", ProcessingStatus.PENDING.value))
        return cls(
            input_type=itype,
            input_id=str(data.get("input_id", str(uuid.uuid4()))),
            filename=data.get("filename"),
            file_bytes_sha256=data.get("file_bytes_sha256"),
            file_path=data.get("file_path"),
            manual_medications=data.get("manual_medications"),
            source_metadata=dict(data.get("source_metadata", {})),
            status=status,
            created_at_utc=str(data.get("created_at_utc", datetime.now(timezone.utc).isoformat()))
        )


@dataclass
class HumanReviewItem:
    """
    Structured review item for unresolved, ambiguous, or low-confidence medications.
    Presented to healthcare clinicians to verify medication identity without guessing.
    """
    raw_text: str
    candidate: Optional[str] = None
    resolution_status: ResolutionStatus = ResolutionStatus.UNRESOLVED
    possible_matches: List[str] = field(default_factory=list)
    ocr_confidence: Optional[float] = None
    resolution_confidence: Optional[float] = None
    reason: str = "Medication requires manual clinical review."
    requires_review: bool = True
    page_number: Optional[int] = None
    bbox: Optional[BoundingBox] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["resolution_status"] = self.resolution_status.value
        if self.bbox:
            d["bbox"] = self.bbox.to_dict()
        return d

    @classmethod
    def from_candidate(cls, cand: MedicationCandidate) -> "HumanReviewItem":
        return cls(
            raw_text=cand.raw_text,
            candidate=cand.candidate_drug,
            resolution_status=cand.resolution_status,
            possible_matches=list(cand.possible_matches),
            ocr_confidence=cand.ocr_confidence,
            resolution_confidence=cand.resolution_confidence,
            reason=cand.review_reason or f"Medication requires manual clinical review ({cand.resolution_status.value}).",
            requires_review=True,
            page_number=cand.source_page,
            bbox=cand.source_bbox
        )


@dataclass
class ExtractionResult:
    """
    Top-level output contract of the Phase 5 ingestion & normalization pipeline.
    Connects parsed medication candidates with the Phase 4 SafetyEngine boundary.
    """
    extraction_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    input_metadata: PrescriptionInput = field(default_factory=lambda: PrescriptionInput(input_type=InputType.MANUAL_LIST, manual_medications=["placeholder"]))
    overall_status: ProcessingStatus = ProcessingStatus.PENDING
    extracted_full_text: str = ""
    ocr_segments: List[OCRSegment] = field(default_factory=list)
    medication_candidates: List[MedicationCandidate] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    source_type: Optional[ExtractionSourceType] = None
    created_at_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def resolved_candidates(self) -> List[MedicationCandidate]:
        """Candidates with resolution_status == RESOLVED (safe for Phase 4 analysis)."""
        return [c for c in self.medication_candidates if c.resolution_status == ResolutionStatus.RESOLVED]

    @property
    def unresolved_candidates(self) -> List[MedicationCandidate]:
        """Candidates with resolution_status != RESOLVED."""
        return [c for c in self.medication_candidates if c.resolution_status != ResolutionStatus.RESOLVED]

    @property
    def ambiguous_candidates(self) -> List[MedicationCandidate]:
        """Candidates with resolution_status == AMBIGUOUS."""
        return [c for c in self.medication_candidates if c.resolution_status == ResolutionStatus.AMBIGUOUS]

    @property
    def review_items(self) -> List[HumanReviewItem]:
        """Structured review objects for all unresolved or ambiguous candidates."""
        return [HumanReviewItem.from_candidate(c) for c in self.unresolved_candidates]

    @property
    def is_safe_for_engine(self) -> bool:
        """
        True ONLY if:
        1. At least one candidate is RESOLVED.
        2. Exactly ZERO unresolved or ambiguous candidates exist.
        """
        return len(self.resolved_candidates) > 0 and len(self.unresolved_candidates) == 0

    @property
    def resolved_canonical_names(self) -> List[str]:
        """List of canonical drug names eligible for Phase 4 SafetyEngine ingestion."""
        return [c.canonical_name for c in self.resolved_candidates if c.canonical_name]

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "extraction_id": self.extraction_id,
            "input_metadata": self.input_metadata.to_dict(),
            "overall_status": self.overall_status.value,
            "extracted_full_text": self.extracted_full_text,
            "ocr_segments": [s.to_dict() for s in self.ocr_segments],
            "medication_candidates": [c.to_dict() for c in self.medication_candidates],
            "review_items": [r.to_dict() for r in self.review_items],
            "warnings": list(self.warnings),
            "errors": list(self.errors),
            "source_type": self.source_type.value if self.source_type else None,
            "created_at_utc": self.created_at_utc,
            "is_safe_for_engine": self.is_safe_for_engine,
            "resolved_count": len(self.resolved_candidates),
            "unresolved_count": len(self.unresolved_candidates)
        }
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExtractionResult":
        inp = PrescriptionInput.from_dict(data["input_metadata"])
        status = ProcessingStatus(data.get("overall_status", ProcessingStatus.PENDING.value))
        stype = ExtractionSourceType(data["source_type"]) if data.get("source_type") else None
        segs = [OCRSegment.from_dict(s) for s in data.get("ocr_segments", [])]
        cands = [MedicationCandidate.from_dict(c) for c in data.get("medication_candidates", [])]
        return cls(
            extraction_id=str(data.get("extraction_id", str(uuid.uuid4()))),
            input_metadata=inp,
            overall_status=status,
            extracted_full_text=str(data.get("extracted_full_text", "")),
            ocr_segments=segs,
            medication_candidates=cands,
            warnings=list(data.get("warnings", [])),
            errors=list(data.get("errors", [])),
            source_type=stype,
            created_at_utc=str(data.get("created_at_utc", datetime.now(timezone.utc).isoformat()))
        )
