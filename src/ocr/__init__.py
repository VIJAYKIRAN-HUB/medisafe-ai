"""
MediSafe AI — Optical Character Recognition & Prescription Input Package
Package: src/ocr

Provides:
- Strict typed input contracts (PrescriptionInput, InputType)
- OCR token and spatial representations (BoundingBox, OCRSegment)
- Structured medication candidates with dual confidence (MedicationCandidate, ResolutionStatus)
- Structured clinician review objects (HumanReviewItem)
- Full extraction response objects (ExtractionResult, ProcessingStatus, ExtractionSourceType)
"""

from src.ocr.schemas import (
    InputType,
    ResolutionStatus,
    ProcessingStatus,
    ExtractionSourceType,
    BoundingBox,
    OCRSegment,
    MedicationCandidate,
    PrescriptionInput,
    HumanReviewItem,
    ExtractionResult
)
from src.ocr.engine import OCREngine, SUPPORTED_IMAGE_EXTENSIONS
from src.ocr.medication_extractor import MedicationExtractor
from src.ocr.normalizer import CandidateNormalizer
from src.ocr.aggregator import (
    PrescriptionStatus,
    MedicationOccurrence,
    ResolvedMedication,
    MedicationPairItem,
    PrescriptionSummary,
    PrescriptionMedicationList,
    PrescriptionAggregator,
    aggregate_candidates
)
from src.ocr.ingestion import DocumentIngestionPipeline, ingest

__all__ = [
    "InputType",
    "ResolutionStatus",
    "ProcessingStatus",
    "ExtractionSourceType",
    "BoundingBox",
    "OCRSegment",
    "MedicationCandidate",
    "PrescriptionInput",
    "HumanReviewItem",
    "ExtractionResult",
    "OCREngine",
    "SUPPORTED_IMAGE_EXTENSIONS",
    "MedicationExtractor",
    "CandidateNormalizer",
    "PrescriptionStatus",
    "MedicationOccurrence",
    "ResolvedMedication",
    "MedicationPairItem",
    "PrescriptionSummary",
    "PrescriptionMedicationList",
    "PrescriptionAggregator",
    "aggregate_candidates",
    "DocumentIngestionPipeline",
    "ingest"
]
