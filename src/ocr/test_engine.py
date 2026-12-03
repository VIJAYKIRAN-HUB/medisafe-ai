"""
MediSafe AI — Phase 5.2 OCR Engine Unit Test Suite
Script: src/ocr/test_engine.py

Tests:
1. Local EasyOCR initialization on CPU.
2. Verified CPU-only execution (gpu=False).
3. Synthetic typed prescription image extraction.
4. Complete OCRSegment conversion.
5. Confidence value bounds [0.0, 1.0].
6. Spatial bounding box geometry.
7. Page number preservation.
8. Invalid file handling (unsupported extensions).
9. Non-image file handling (corrupted/fake image).
10. Empty 0-byte file handling.
11. Blank image behavior (safe empty result).
12. Missing file handling (FileNotFoundError).
"""

import sys
import unittest
from pathlib import Path
from PIL import Image, ImageDraw

# Add project root to sys.path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from src.ocr.schemas import BoundingBox, OCRSegment
from src.ocr.engine import OCREngine, SUPPORTED_IMAGE_EXTENSIONS

TEST_ASSETS_DIR = WORKSPACE_ROOT / "data" / "test_assets" / "ocr"


def setup_synthetic_test_assets():
    """Programmatically generate synthetic test images."""
    TEST_ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Typed prescription image
    rx_path = TEST_ASSETS_DIR / "synthetic_prescription.png"
    img = Image.new("RGB", (600, 300), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    lines = [
        "Rx Prescription",
        "Warfarin 5 mg",
        "Amiodarone 200 mg",
        "Atorvastatin 20 mg"
    ]
    y = 30
    for line in lines:
        draw.text((40, y), line, fill=(0, 0, 0))
        y += 50
    img.save(rx_path, format="PNG")

    # 2. Blank white image
    blank_path = TEST_ASSETS_DIR / "blank_image.png"
    blank_img = Image.new("RGB", (400, 200), color=(255, 255, 255))
    blank_img.save(blank_path, format="PNG")

    # 3. Corrupted fake image (text file named .png)
    fake_path = TEST_ASSETS_DIR / "fake_image.png"
    with open(fake_path, "w", encoding="utf-8") as f:
        f.write("This is not a real image binary file.")

    # 4. Zero-byte empty file
    empty_path = TEST_ASSETS_DIR / "empty_file.png"
    with open(empty_path, "wb") as f:
        pass

    # 5. Unsupported file extension
    txt_path = TEST_ASSETS_DIR / "document.txt"
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("Text document")

    return rx_path, blank_path, fake_path, empty_path, txt_path


class TestOCREngine(unittest.TestCase):
    """Unit test suite for local EasyOCR engine."""

    @classmethod
    def setUpClass(cls):
        cls.rx_img, cls.blank_img, cls.fake_img, cls.empty_img, cls.txt_file = setup_synthetic_test_assets()
        # Initialize engine on CPU
        cls.engine = OCREngine(gpu=False)

    def test_01_engine_initialization_cpu(self):
        """Test 1: Engine initializes cleanly with explicit CPU configuration."""
        self.assertFalse(self.engine.gpu)
        self.assertIsNotNone(self.engine.reader)
        self.assertIn("en", self.engine.languages)

    def test_02_synthetic_image_extraction(self):
        """Test 2: Synthetic prescription image produces extracted segments."""
        segments = self.engine.extract_image(self.rx_img, page_number=1)
        self.assertTrue(len(segments) > 0, "OCR should detect text tokens in typed prescription image.")

    def test_03_ocr_segment_conversion_and_types(self):
        """Test 3: Extracted items cleanly convert to OCRSegment schema objects."""
        segments = self.engine.extract_image(self.rx_img, page_number=1)
        for seg in segments:
            self.assertIsInstance(seg, OCRSegment)
            self.assertIsInstance(seg.text, str)
            self.assertTrue(len(seg.text.strip()) > 0)
            self.assertEqual(seg.source_info, "EasyOCR_cpu")

    def test_04_confidence_range(self):
        """Test 4: OCR confidence scores are bounded within [0.0, 1.0]."""
        segments = self.engine.extract_image(self.rx_img, page_number=1)
        for seg in segments:
            self.assertIsNotNone(seg.ocr_confidence)
            self.assertTrue(0.0 <= seg.ocr_confidence <= 1.0)

    def test_05_bounding_box_validity(self):
        """Test 5: Spatial bounding box geometry and coordinates are strictly valid."""
        segments = self.engine.extract_image(self.rx_img, page_number=1)
        for seg in segments:
            if seg.bbox is not None:
                self.assertIsInstance(seg.bbox, BoundingBox)
                self.assertLessEqual(seg.bbox.x_min, seg.bbox.x_max)
                self.assertLessEqual(seg.bbox.y_min, seg.bbox.y_max)
                self.assertTrue(seg.bbox.x_min >= 0.0)
                self.assertTrue(seg.bbox.y_min >= 0.0)

    def test_06_page_number_preservation(self):
        """Test 6: User-provided page number is preserved across all output segments."""
        segments = self.engine.extract_image(self.rx_img, page_number=5)
        for seg in segments:
            self.assertEqual(seg.page_number, 5)

    def test_07_invalid_page_number_rejection(self):
        """Test 7: Invalid page number (< 1) raises ValueError."""
        with self.assertRaises(ValueError):
            self.engine.extract_image(self.rx_img, page_number=0)
        with self.assertRaises(ValueError):
            self.engine.extract_image(self.rx_img, page_number=-1)

    def test_08_missing_file_handling(self):
        """Test 8: Missing file raises FileNotFoundError."""
        with self.assertRaises(FileNotFoundError):
            self.engine.extract_image(TEST_ASSETS_DIR / "non_existent_rx_file_999.png")

    def test_09_non_image_corrupted_file_handling(self):
        """Test 9: Corrupted or non-image file raises ValueError."""
        with self.assertRaises(ValueError):
            self.engine.extract_image(self.fake_img)

    def test_10_empty_zero_byte_file_handling(self):
        """Test 10: Empty 0-byte file raises ValueError."""
        with self.assertRaises(ValueError):
            self.engine.extract_image(self.empty_img)

    def test_11_unsupported_extension_handling(self):
        """Test 11: Unsupported file extension raises ValueError."""
        with self.assertRaises(ValueError):
            self.engine.extract_image(self.txt_file)

    def test_12_blank_image_safe_handling(self):
        """Test 12: Blank image returns empty list without error or hallucination."""
        segments = self.engine.extract_image(self.blank_img, page_number=1)
        self.assertIsInstance(segments, list)
        self.assertEqual(len(segments), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
