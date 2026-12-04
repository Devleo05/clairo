"""Tests for the synthetic multimodal assignment fixtures."""

import re
from pathlib import Path
from tempfile import TemporaryDirectory
import unicodedata

import fitz
from PIL import Image

from mock_data import generate_inputs


def _value(text: str) -> int:
    digits = re.sub(r"[^0-9]", "", text)
    return int(digits)


def _normalized_pdf_text(document) -> str:
    text = " ".join(page.get_text() for page in document)
    return unicodedata.normalize("NFKC", text).replace("\u00ad", "")


def test_generated_files_have_expected_formats_and_are_readable():
    with TemporaryDirectory() as directory:
        _verify_generated_documents(Path(directory))


def _verify_generated_documents(inputs: Path):
    generate_inputs.generate_documents(inputs)

    invoice = (inputs / "priya_pt_invoice.png").read_bytes()
    report = (inputs / "aarav_mri_report.pdf").read_bytes()
    estimate = (inputs / "surgeon_estimate.jpg").read_bytes()
    first_generation = {
        "priya_pt_invoice.png": invoice,
        "aarav_mri_report.pdf": report,
        "surgeon_estimate.jpg": estimate,
    }
    assert invoice.startswith(b"\x89PNG\r\n\x1a\n")
    assert report.startswith(b"%PDF-")
    assert estimate.startswith(b"\xff\xd8\xff")

    with Image.open(inputs / "priya_pt_invoice.png") as image:
        assert image.format == "PNG"
        assert image.size == (1700, 2200)
        image.verify()
    with Image.open(inputs / "surgeon_estimate.jpg") as image:
        assert image.format == "JPEG"
        assert image.size == (1700, 2200)
        image.verify()

    with fitz.open(inputs / "aarav_mri_report.pdf") as document:
        assert len(document) == 1
        assert document[0].get_text().strip()

    generate_inputs.generate_documents(inputs)
    assert {
        name: (inputs / name).read_bytes()
        for name in first_generation
    } == first_generation


def test_pt_invoice_facts_are_present_and_codes_remain_missing():
    text = "\n".join(line for _, line in generate_inputs.INVOICE_LINES)
    text += "\n" + "\n".join(generate_inputs.INVOICE_NOTES)

    assert "Patient: Priya Sen" in text
    assert "Physical Therapy Evaluation and Therapeutic Exercise" in text
    assert "TOTAL CHARGES: ₹30,000" in text
    assert "synthetic" in text.lower()
    assert "simulated handwriting" in generate_inputs.HANDWRITING_LABEL.lower()
    assert "No CPT code is stated" in text
    assert "No ICD-10 diagnosis code is stated" in text
    assert not re.search(r"\bCPT\s*(97161|97110)\b", text, re.IGNORECASE)
    assert not re.search(r"\bICD-?10\s+[A-Z]\d{2}", text, re.IGNORECASE)


def test_mri_pdf_contains_the_assignment_findings():
    with TemporaryDirectory() as directory:
        path = generate_inputs.generate_mri_report(Path(directory))
        with fitz.open(path) as document:
            text = _normalized_pdf_text(document)

    assert "SYNTHETIC DEMO DOCUMENT" in text
    assert "Patient: Aarav Sen" in text
    assert "Complete tear of the anterior cruciate ligament (ACL)" in text
    assert "Medial meniscus tear" in text
    assert "No ICD10 code is supplied" in text


def test_estimate_lines_match_codes_and_total():
    text = "\n".join(line for _, line in generate_inputs.ESTIMATE_LINES)
    amounts = re.findall(r"(?:Estimated charge|ESTIMATED TOTAL):\s*(₹[0-9,]+)", text)

    assert "CPT 29888 — Arthroscopically aided ACL reconstruction" in text
    assert "CPT 29881 — Arthroscopy, knee, surgical; with meniscectomy" in text
    assert len(amounts) == 3
    assert _value(amounts[0]) == 350_000
    assert _value(amounts[1]) == 100_000
    assert _value(amounts[2]) == _value(amounts[0]) + _value(amounts[1]) == 450_000
    assert generate_inputs.SYNTHETIC_LABEL == "SYNTHETIC DEMO DOCUMENT — NOT A REAL RECORD"
