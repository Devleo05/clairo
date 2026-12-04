"""Unit tests for document upload validation, classification, and CPT validation."""

from backend.services.extraction import (
    classify_document,
    validate_cpt_code,
    validate_upload,
)


def test_validate_upload_magic_bytes():
    mime, sha = validate_upload("aarav_mri_report.pdf", b"%PDF-1.4 fake pdf")
    assert mime == "application/pdf"
    assert len(sha) == 64

    mime_png, _ = validate_upload("priya_pt_invoice.png", b"\x89PNG\r\n\x1a\n fake png")
    assert mime_png == "image/png"


def test_validate_upload_rejects_payload_over_configured_limit():
    try:
        validate_upload("oversized.pdf", b"%PDF" + b"x" * (10 * 1024 * 1024))
    except ValueError as exc:
        assert "10 MB limit" in str(exc)
    else:
        raise AssertionError("oversized input should be rejected")


def test_classify_document():
    assert classify_document("priya_pt_invoice.png") == "pt_invoice"
    assert classify_document("aarav_mri_report.pdf") == "mri_report"
    assert classify_document("surgeon_estimate.jpg") == "surgeon_estimate"
    assert classify_document("user_query.txt") == "user_query"


def test_validate_cpt_code():
    ok = validate_cpt_code("29888", "Arthroscopically aided ACL reconstruction")
    assert ok["valid"] is True

    bad = validate_cpt_code("29888", "Physical therapy exercise")
    assert bad["valid"] is False
