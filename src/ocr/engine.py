"""
MediSafe AI — Modular Local OCR Engine
Module: src/ocr/engine.py

Provides local, CPU-only Optical Character Recognition wrapping EasyOCR.
Features:
- Enforces CPU execution (gpu=False) for zero-CUDA environments.
- Comprehensive image validation (format, header integrity, dimensions, non-empty).
- Directly maps native EasyOCR 4-point polygon detections into typed OCRSegment objects.
- Preserves raw text, OCR confidence [0.0, 1.0], spatial bounding polygons, and page metadata.
- Zero leakage of EasyOCR-specific objects outside this module.
"""

from pathlib import Path
from typing import List, Optional, Union, Set
from PIL import Image
import os

from src.ocr.schemas import BoundingBox, OCRSegment

# Approved image extensions for prescription documents
SUPPORTED_IMAGE_EXTENSIONS: Set[str] = {
    ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"
}


class OCREngine:
    """
    Modular OCR engine using local EasyOCR configured strictly for CPU execution.
    """

    def __init__(
        self,
        languages: Optional[List[str]] = None,
        gpu: bool = False,
        model_storage_directory: Optional[Union[str, Path]] = None,
        download_enabled: bool = True
    ):
        """
        Initialize the OCR engine.
        gpu is forced to False by default to maintain CPU-only execution.
        """
        import easyocr

        self.languages = languages or ["en"]
        self.gpu = False  # Strictly enforce CPU execution per project specification
        self.model_storage_directory = str(model_storage_directory) if model_storage_directory else None
        self.download_enabled = download_enabled

        # Initialize local EasyOCR Reader
        self.reader = easyocr.Reader(
            lang_list=self.languages,
            gpu=self.gpu,
            model_storage_directory=self.model_storage_directory,
            download_enabled=self.download_enabled
        )

    def validate_image_path(self, image_path: Union[str, Path]) -> Path:
        """
        Thoroughly validate image file:
        - File exists and is a file.
        - Non-zero file size.
        - Supported file extension.
        - Valid image header and non-zero dimensions via Pillow.
        Raises FileNotFoundError or ValueError if invalid.
        """
        p = Path(image_path)

        if not p.exists():
            raise FileNotFoundError(f"Image file does not exist: {p}")

        if not p.is_file():
            raise ValueError(f"Path is not a file: {p}")

        if p.stat().st_size == 0:
            raise ValueError(f"Image file is empty (0 bytes): {p}")

        ext = p.suffix.lower()
        if ext not in SUPPORTED_IMAGE_EXTENSIONS:
            raise ValueError(
                f"Unsupported image format '{ext}'. Supported formats: {sorted(list(SUPPORTED_IMAGE_EXTENSIONS))}"
            )

        # Validate image integrity and dimensions using Pillow
        try:
            with Image.open(p) as img:
                img.verify()
        except Exception as e:
            raise ValueError(f"Corrupted or unreadable image file '{p}': {e}")

        with Image.open(p) as img:
            width, height = img.size
            if width <= 0 or height <= 0:
                raise ValueError(f"Invalid image dimensions ({width}x{height}) in '{p}'.")

        return p

    def extract_image(
        self,
        image_path: Union[str, Path],
        page_number: int = 1
    ) -> List[OCRSegment]:
        """
        Extract text tokens and bounding boxes from an image file.
        Returns a list of structured OCRSegment objects.
        """
        if page_number < 1:
            raise ValueError(f"page_number must be >= 1, got {page_number}.")

        valid_path = self.validate_image_path(image_path)

        # Execute local EasyOCR inference
        # Returns list of tuples: (polygon_coordinates, text, confidence)
        raw_results = self.reader.readtext(str(valid_path))

        segments: List[OCRSegment] = []
        for item in raw_results:
            if len(item) < 3:
                continue

            poly, text, conf = item[0], item[1], item[2]
            text_str = str(text).strip()
            if not text_str:
                continue

            # Construct spatial bounding box
            bbox = None
            try:
                bbox = BoundingBox.from_easyocr_polygon(poly)
            except Exception:
                # Fallback if polygon is irregular
                pass

            # Clamping confidence to [0.0, 1.0]
            confidence_clamped = max(0.0, min(1.0, float(conf)))

            segment = OCRSegment(
                text=text_str,
                ocr_confidence=confidence_clamped,
                page_number=page_number,
                bbox=bbox,
                source_info="EasyOCR_cpu"
            )
            segments.append(segment)

        return segments
