"""Tests for searchable PDF extraction and explicit OCR outcomes."""

import io
import sys
from pathlib import Path
from unittest import SkipTest
from unittest.mock import patch

import fitz
from PIL import Image

from backend.services import extraction
from backend.services.document_structuring import structure_document


def _normalize(text: str) -> str:
    return text.replace("\u00a0", " ").replace("\u00ad", "")


def _scanned_pdf(image_bytes: bytes) -> bytes:
    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    image.thumbnail((850, 1100))
    jpeg = io.BytesIO()
    image.save(jpeg, format="JPEG", quality=72)
    document = fitz.open()
    page = document.new_page(width=595, height=842)
    page.insert_image(page.rect, stream=jpeg.getvalue())
    content = document.tobytes()
    document.close()
    return content


def test_searchable_pdf_extraction_preserves_source_and_page():
    content = (Path(__file__).resolve().parents[2] / "mock_data/inputs/aarav_mri_report.pdf").read_bytes()
    result = extraction.extract_document_text("aarav_mri_report.pdf", content)

    assert result["status"] == "extracted"
    assert result["pages"][0]["method"] == "native_pdf"
    assert result["pages"][0]["page_number"] == 1
    assert result["pages"][0]["source"] == "aarav_mri_report.pdf"
    assert result["confidence"] is None
    text = _normalize(result["text"])
    assert "Complete tear of the anterior cruciate ligament (ACL)" in text
    assert "Medial meniscus tear" in text


def test_preprocess_image_applies_exif_orientation_and_grayscale():
    image = Image.new("RGB", (20, 10), "white")
    exif = Image.Exif()
    exif[274] = 6
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif)

    processed = extraction.preprocess_image(buffer.getvalue())
    assert processed.mode == "L"
    assert processed.size == (10, 20)


def test_invalid_document_returns_explicit_invalid_state():
    result = extraction.extract_document_text("not-a-document.pdf", b"not a PDF")
    assert result["status"] == "invalid"
    assert result["text"] == ""
    assert result["reason"]


def test_missing_tesseract_returns_unavailable_without_false_success():
    image = (Path(__file__).resolve().parents[2] / "mock_data/inputs/priya_pt_invoice.png").read_bytes()
    with patch("backend.services.extraction.shutil.which", return_value=None):
        result = extraction.extract_document_text("priya_pt_invoice.png", image)

    assert result["status"] == "unavailable"
    assert result["text"] == ""
    assert "Tesseract executable" in result["reason"]


def test_missing_pytesseract_dependency_returns_unavailable():
    image = (Path(__file__).resolve().parents[2] / "mock_data/inputs/priya_pt_invoice.png").read_bytes()
    with patch.dict(sys.modules, {"pytesseract": None}):
        result = extraction.extract_document_text("priya_pt_invoice.png", image)

    assert result["status"] == "unavailable"
    assert "pytesseract Python dependency" in result["reason"]


def test_low_confidence_ocr_retries_once_and_requires_review():
    image = (Path(__file__).resolve().parents[2] / "mock_data/inputs/priya_pt_invoice.png").read_bytes()
    with patch("backend.services.extraction.shutil.which", return_value="/fake/tesseract"):
        with patch(
            "backend.services.extraction._run_tesseract",
            side_effect=[
                {"text": "TOTAL CHARGES", "confidence": 42.0},
                {"text": "TOTAL CHARGES", "confidence": 48.0},
            ],
        ) as run_ocr:
            result = extraction.extract_document_text("priya_pt_invoice.png", image)

    assert run_ocr.call_count == 2
    assert result["status"] == "needs_review"
    assert result["pages"][0]["attempts"] == 2
    assert result["confidence"] == 48.0


def test_scanned_pdf_uses_ocr_fallback_and_reports_unavailable():
    image = (Path(__file__).resolve().parents[2] / "mock_data/inputs/priya_pt_invoice.png").read_bytes()
    content = _scanned_pdf(image)
    with patch("backend.services.extraction.shutil.which", return_value=None):
        result = extraction.extract_document_text("scanned_report.pdf", content)

    assert result["status"] == "unavailable"
    assert result["pages"][0]["method"] == "tesseract"
    assert result["pages"][0]["status"] == "unavailable"
    assert result["text"] == ""


def test_real_tesseract_ocr_of_generated_invoice_when_available():
    _, unavailable_reason = extraction._tesseract_module()
    if unavailable_reason:
        raise SkipTest(unavailable_reason)
    image = (Path(__file__).resolve().parents[2] / "mock_data/inputs/priya_pt_invoice.png").read_bytes()
    result = extraction.extract_document_text("priya_pt_invoice.png", image)
    assert result["status"] == "needs_review"
    text = _normalize(result["text"]).lower()
    assert "priya" in text
    conflicts = result["pages"][0]["amount_conflicts"]
    assert conflicts[0]["label"] == "total charges"
    candidates = {item["value_rupees"] for item in conflicts[0]["candidates"]}
    assert {30000, 230000, 730000}.issubset(candidates)
    structured = structure_document(result)
    assert structured.stated_total_rupees.value == 730000
    assert structured.review_required
    assert structured.ocr_amount_conflicts


def test_real_tesseract_estimate_total_candidates_retain_the_conflict():
    _, unavailable_reason = extraction._tesseract_module()
    if unavailable_reason:
        raise SkipTest(unavailable_reason)
    path = Path(__file__).resolve().parents[2] / "mock_data/inputs/surgeon_estimate.jpg"
    result = extraction.extract_document_text(path.name, path.read_bytes())

    assert result["status"] == "needs_review"
    conflict = next(item for item in result["pages"][0]["amount_conflicts"]
                    if item["label"] == "estimated total")
    candidates = {item["value_rupees"] for item in conflict["candidates"]}
    assert 450000 in candidates
    assert 2450000 in candidates


def test_real_tesseract_ocr_fallback_for_scanned_pdf_when_available():
    _, unavailable_reason = extraction._tesseract_module()
    if unavailable_reason:
        raise SkipTest(unavailable_reason)
    image = (Path(__file__).resolve().parents[2] / "mock_data/inputs/priya_pt_invoice.png").read_bytes()
    result = extraction.extract_document_text("scanned_invoice.pdf", _scanned_pdf(image))

    assert result["status"] == "needs_review"
    assert result["pages"][0]["method"] == "tesseract"
    candidates = {
        candidate["value_rupees"]
        for conflict in result["pages"][0]["amount_conflicts"]
        for candidate in conflict["candidates"]
    }
    assert 30000 in candidates
