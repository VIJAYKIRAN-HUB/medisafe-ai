"""
MediSafe AI — End-to-End Document Ingestion Pipeline Orchestrator
Module: src/ocr/ingestion.py

Orchestrates the complete document ingestion pipeline across:
1. Manual medication lists
2. Image prescription files (PNG, JPG, WEBP, BMP, TIFF)
3. Digital and scanned PDF documents (PyMuPDF + local EasyOCR)

SAFETY-CRITICAL INVARIANTS:
1. Pure orchestration layer: strictly zero clinical decision making, risk scoring, or prescribing.
2. Reuses existing audited modules: OCREngine, MedicationExtractor, CandidateNormalizer, PrescriptionAggregator.
3. Deterministic PDF routing: evaluates digital text layers per page; routes to OCR only when text layer is absent.
4. Partial page failure handling: preserves successful page extractions, logs page failures, and forces
   processing_complete=False and phase4_eligible=False.
5. Strict Phase 4 handoff gate: only inputs achieving READY_FOR_SAFETY_ANALYSIS can pass canonical drug
   identities downstream via to_phase4_input(). Raw OCR text is never passed into Phase 4.
"""

from pathlib import Path
from typing import Dict, List, Optional, Union, Tuple, Any
import tempfile
import uuid
import os
import pymupdf as fitz

from src.ocr.schemas import (
    BoundingBox,
    OCRSegment,
    MedicationCandidate,
    PrescriptionInput,
    InputType,
    ExtractionSourceType,
    ResolutionStatus
)
from src.ocr.engine import OCREngine, SUPPORTED_IMAGE_EXTENSIONS
from src.ocr.medication_extractor import MedicationExtractor
from src.ocr.normalizer import CandidateNormalizer
from src.ocr.aggregator import (
    PrescriptionStatus,
    PrescriptionMedicationList,
    PrescriptionAggregator
)


class DocumentIngestionPipeline:
    """
    Unified end-to-end prescription document ingestion and normalization orchestrator.
    """

    def __init__(
        self,
        ocr_engine: Optional[OCREngine] = None,
        medication_extractor: Optional[MedicationExtractor] = None,
        candidate_normalizer: Optional[CandidateNormalizer] = None,
        aggregator: Optional[PrescriptionAggregator] = None
    ):
        self._ocr_engine = ocr_engine
        self.medication_extractor = medication_extractor or MedicationExtractor()
        self.candidate_normalizer = candidate_normalizer or CandidateNormalizer()
        self.aggregator = aggregator or PrescriptionAggregator()

    @property
    def ocr_engine(self) -> OCREngine:
        """Lazy-initialize OCREngine on demand to avoid unnecessary EasyOCR model loads."""
        if self._ocr_engine is None:
            self._ocr_engine = OCREngine()
        return self._ocr_engine

    def ingest(self, prescription_input: PrescriptionInput) -> PrescriptionMedicationList:
        """
        Main entry point: Ingest a PrescriptionInput (Manual, Image, or PDF) and return
        a structured, provenance-preserving PrescriptionMedicationList.
        """
        if not isinstance(prescription_input, PrescriptionInput):
            raise TypeError(f"Expected PrescriptionInput, got {type(prescription_input)}")

        if prescription_input.input_type == InputType.MANUAL_LIST:
            return self._ingest_manual(prescription_input)
        elif prescription_input.input_type == InputType.IMAGE:
            return self._ingest_image(prescription_input)
        elif prescription_input.input_type == InputType.PDF:
            return self._ingest_pdf(prescription_input)
        else:
            raise ValueError(f"Unsupported prescription input type: {prescription_input.input_type}")

    def ingest_manual(
        self,
        medications: List[str],
        prescription_id: Optional[str] = None
    ) -> PrescriptionMedicationList:
        """Convenience method to ingest a manual list of medication strings."""
        input_id = prescription_id or str(uuid.uuid5(uuid.NAMESPACE_URL, f"medisafe://manual/{'|'.join(medications)}"))
        inp = PrescriptionInput(
            input_type=InputType.MANUAL_LIST,
            input_id=input_id,
            manual_medications=medications
        )
        return self.ingest(inp)

    def ingest_file(
        self,
        file_path: Union[str, Path],
        prescription_id: Optional[str] = None
    ) -> PrescriptionMedicationList:
        """Convenience method to ingest an image or PDF file path."""
        p = Path(file_path)
        ext = p.suffix.lower()

        if ext == ".pdf":
            itype = InputType.PDF
        elif ext in SUPPORTED_IMAGE_EXTENSIONS:
            itype = InputType.IMAGE
        else:
            # Let _ingest_image or _ingest_pdf handle and record the unsupported error
            itype = InputType.IMAGE

        input_id = prescription_id or str(uuid.uuid5(uuid.NAMESPACE_URL, f"medisafe://file/{p.name}"))
        inp = PrescriptionInput(
            input_type=itype,
            input_id=input_id,
            filename=p.name,
            file_path=str(p)
        )
        return self.ingest(inp)

    # =========================================================================
    # Pipeline 1: Manual List Ingestion
    # =========================================================================
    def _ingest_manual(self, inp: PrescriptionInput) -> PrescriptionMedicationList:
        """Process manual medication strings through standard downstream extractor & normalizer."""
        pid = inp.input_id
        meds = inp.manual_medications or []

        segments: List[OCRSegment] = []
        for idx, line in enumerate(meds):
            cleaned = line.strip()
            if cleaned:
                seg_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"medisafe://manual_segment/{pid}/{idx}/{cleaned}"))
                segments.append(
                    OCRSegment(
                        text=cleaned,
                        ocr_confidence=None,  # Manual input has no OCR confidence
                        page_number=1,
                        bbox=None,
                        source_info=ExtractionSourceType.MANUAL_ENTRY.value,
                        segment_id=seg_id
                    )
                )

        if not segments:
            res = self.aggregator.aggregate_candidates([], prescription_id=pid)
            res.source_type = ExtractionSourceType.MANUAL_ENTRY.value
            res.page_count = 1
            res.errors.append("Empty or whitespace-only manual medication list.")
            return res

        # Standard extraction, normalization, and aggregation pipeline
        raw_candidates = self.medication_extractor.extract_candidates(segments)
        normalized_candidates = self.candidate_normalizer.resolve_candidates(raw_candidates)
        result = self.aggregator.aggregate_candidates(normalized_candidates, prescription_id=pid)

        result.source_type = ExtractionSourceType.MANUAL_ENTRY.value
        result.page_count = 1
        result.processing_complete = True
        return result

    # =========================================================================
    # Pipeline 2: Image File Ingestion
    # =========================================================================
    def _ingest_image(self, inp: PrescriptionInput) -> PrescriptionMedicationList:
        """Process image file through OCREngine, extractor, normalizer, and aggregator."""
        pid = inp.input_id
        file_path_str = inp.file_path or inp.filename

        if not file_path_str:
            res = self.aggregator.aggregate_candidates([], prescription_id=pid)
            res.source_type = ExtractionSourceType.IMAGE_OCR.value
            res.errors.append("No file_path or filename specified for IMAGE input.")
            res.processing_complete = False
            return res

        p = Path(file_path_str)

        # Validate existence & extension safely
        if not p.exists():
            res = self.aggregator.aggregate_candidates([], prescription_id=pid)
            res.source_type = ExtractionSourceType.IMAGE_OCR.value
            res.errors.append(f"Image file does not exist: {p}")
            res.review_reasons.append(f"File missing: {p.name}")
            res.processing_complete = False
            return res

        ext = p.suffix.lower()
        if ext not in SUPPORTED_IMAGE_EXTENSIONS:
            res = self.aggregator.aggregate_candidates([], prescription_id=pid)
            res.source_type = ExtractionSourceType.IMAGE_OCR.value
            res.errors.append(f"Unsupported image extension '{ext}'.")
            res.review_reasons.append(f"Unsupported image file format: {ext}")
            res.processing_complete = False
            return res

        # Run OCR with exception handling for corrupted images
        try:
            segments = self.ocr_engine.extract_image(p, page_number=1)
        except Exception as e:
            res = self.aggregator.aggregate_candidates([], prescription_id=pid)
            res.source_type = ExtractionSourceType.IMAGE_OCR.value
            res.errors.append(f"Image OCR failure: {e}")
            res.review_reasons.append(f"Image unreadable or corrupted: {e}")
            res.processing_complete = False
            return res

        # Standard extraction, normalization, and aggregation pipeline
        raw_candidates = self.medication_extractor.extract_candidates(segments)
        normalized_candidates = self.candidate_normalizer.resolve_candidates(raw_candidates)
        result = self.aggregator.aggregate_candidates(normalized_candidates, prescription_id=pid)

        result.source_type = ExtractionSourceType.IMAGE_OCR.value
        result.page_count = 1
        result.processing_complete = True
        return result

    # =========================================================================
    # Pipeline 3: PDF Document Ingestion (Hybrid Digital / Scanned)
    # =========================================================================
    def _ingest_pdf(self, inp: PrescriptionInput) -> PrescriptionMedicationList:
        """
        Process PDF document.
        Evaluates digital text layer per page:
        - If usable digital text layer is present: extracts text directly.
        - If scanned or image-based page: renders page to image and runs OCR.
        """
        pid = inp.input_id
        file_path_str = inp.file_path or inp.filename

        if not file_path_str:
            res = self.aggregator.aggregate_candidates([], prescription_id=pid)
            res.source_type = ExtractionSourceType.DIGITAL_PDF_TEXT.value
            res.errors.append("No file_path or filename specified for PDF input.")
            res.processing_complete = False
            return res

        p = Path(file_path_str)

        if not p.exists():
            res = self.aggregator.aggregate_candidates([], prescription_id=pid)
            res.source_type = ExtractionSourceType.DIGITAL_PDF_TEXT.value
            res.errors.append(f"PDF file does not exist: {p}")
            res.review_reasons.append(f"File missing: {p.name}")
            res.processing_complete = False
            return res

        if p.suffix.lower() != ".pdf":
            res = self.aggregator.aggregate_candidates([], prescription_id=pid)
            res.source_type = ExtractionSourceType.DIGITAL_PDF_TEXT.value
            res.errors.append(f"File is not a PDF: {p.name}")
            res.review_reasons.append(f"Invalid extension for PDF: {p.suffix}")
            res.processing_complete = False
            return res

        try:
            doc = fitz.open(str(p))
        except Exception as e:
            res = self.aggregator.aggregate_candidates([], prescription_id=pid)
            res.source_type = ExtractionSourceType.DIGITAL_PDF_TEXT.value
            res.errors.append(f"PDF open error: {e}")
            res.review_reasons.append(f"PDF unreadable or corrupted: {e}")
            res.processing_complete = False
            return res

        total_pages = doc.page_count
        if total_pages == 0:
            doc.close()
            res = self.aggregator.aggregate_candidates([], prescription_id=pid)
            res.source_type = ExtractionSourceType.DIGITAL_PDF_TEXT.value
            res.errors.append("PDF contains zero pages.")
            res.review_reasons.append("Empty PDF document.")
            res.processing_complete = False
            return res

        all_segments: List[OCRSegment] = []
        page_errors: List[str] = []
        all_pages_succeeded = True
        sources_used: set = set()

        for page_idx in range(total_pages):
            page_num = page_idx + 1
            try:
                page = doc[page_idx]
                raw_text = page.get_text("text") or ""
                alnum_chars = sum(1 for c in raw_text if c.isalnum())

                # Routing Rule: If page contains >= 10 alphanumeric chars, use digital text
                if alnum_chars >= 10:
                    sources_used.add(ExtractionSourceType.DIGITAL_PDF_TEXT.value)
                    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
                    for line in lines:
                        all_segments.append(
                            OCRSegment(
                                text=line,
                                ocr_confidence=None,  # Direct text has no OCR confidence
                                page_number=page_num,
                                bbox=None,
                                source_info=ExtractionSourceType.DIGITAL_PDF_TEXT.value
                            )
                        )
                else:
                    # Scanned page path: render page to image and run OCR
                    sources_used.add(ExtractionSourceType.SCANNED_PDF_OCR.value)
                    pix = page.get_pixmap(dpi=200)

                    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                        tmp_path = Path(tmp.name)
                    pix.save(str(tmp_path))

                    try:
                        page_segs = self.ocr_engine.extract_image(tmp_path, page_number=page_num)
                        all_segments.extend(page_segs)
                    finally:
                        if tmp_path.exists():
                            try:
                                tmp_path.unlink()
                            except Exception:
                                pass

            except Exception as e:
                all_pages_succeeded = False
                err_msg = f"Error processing PDF page {page_num}: {e}"
                page_errors.append(err_msg)

        doc.close()

        # Run extraction & normalization
        raw_candidates = self.medication_extractor.extract_candidates(all_segments)
        normalized_candidates = self.candidate_normalizer.resolve_candidates(raw_candidates)
        result = self.aggregator.aggregate_candidates(normalized_candidates, prescription_id=pid)

        result.page_count = total_pages
        if len(sources_used) == 1:
            result.source_type = next(iter(sources_used))
        elif len(sources_used) > 1:
            result.source_type = "PDF_HYBRID"
        else:
            result.source_type = ExtractionSourceType.DIGITAL_PDF_TEXT.value

        # Handle partial page failures
        if not all_pages_succeeded:
            result.processing_complete = False
            result.overall_status = PrescriptionStatus.PARTIAL_REVIEW
            result.phase4_eligible = False
            result.requires_review = True
            result.errors.extend(page_errors)
            result.review_reasons.extend(page_errors)
        else:
            result.processing_complete = True

        return result


def ingest(prescription_input: PrescriptionInput) -> PrescriptionMedicationList:
    """Convenience function for document ingestion."""
    pipeline = DocumentIngestionPipeline()
    return pipeline.ingest(prescription_input)
