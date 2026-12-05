"""Structured extraction tests using the generated synthetic input facts."""

from pathlib import Path

from backend.models.documents import EvidenceSource
from backend.services.document_structuring import structure_document
from backend.services.extraction import extract_document_text


ROOT = Path(__file__).resolve().parents[2]


def _recognized_result(filename: str, text: str, confidence=None, status="extracted"):
    return {
        "filename": filename,
        "document_type": "pt_invoice" if "pt_invoice" in filename else "surgeon_estimate",
        "status": status,
        "text": text,
        "confidence": confidence,
        "pages": [{
            "page_number": 1,
            "source": filename,
            "method": "test_recognized_text",
            "text": text,
            "confidence": confidence,
            "status": status,
        }],
    }


def test_mri_findings_and_patient_are_extracted_with_page_provenance():
    content = (ROOT / "mock_data/inputs/aarav_mri_report.pdf").read_bytes()
    document = structure_document(extract_document_text("aarav_mri_report.pdf", content))

    assert document.patient_name.value == "Aarav Sen"
    assert len(document.findings) == 2
    assert any("anterior cruciate ligament" in field.value for field in document.findings)
    assert any("Medial meniscus tear" in field.value for field in document.findings)
    assert all(field.source_filename == "aarav_mri_report.pdf" for field in document.findings)
    assert all(field.page_number == 1 for field in document.findings)
    assert document.icd10_code.source_type == EvidenceSource.MISSING
    assert document.icd10_code.source_filename == "aarav_mri_report.pdf"


def test_estimate_extracts_code_amounts_and_reconciles_total():
    recognized_text = (
        "Patient: Aarav Sen\n"
        "CPT 29888 — Arthroscopically aided ACL reconstruction\n"
        "Estimated charge: ₹3,50,000\n"
        "CPT 29881 — Arthroscopy, knee, surgical; with meniscectomy\n"
        "Estimated charge: ₹1,00,000\n"
        "ESTIMATED TOTAL: ₹4,50,000"
    )
    document = structure_document(_recognized_result("surgeon_estimate.jpg", recognized_text))

    assert document.patient_name.value == "Aarav Sen"
    assert [(item.cpt_code.value, item.amount_rupees.value) for item in document.line_items] == [
        ("29888", 350000), ("29881", 100000)
    ]
    assert document.stated_total_rupees.value == 450000
    assert document.validation[0].passed
    assert not document.review_required
    assert all(candidate.confirmation_status == "candidate" for candidate in document.candidate_codes)
    assert all(item.amount_rupees.source_filename == "surgeon_estimate.jpg" for item in document.line_items)


def test_estimate_total_mismatch_is_flagged_for_review():
    recognized_text = (
        "Patient: Aarav Sen\nCPT 29888 — ACL reconstruction\nEstimated charge: ₹3,50,000\n"
        "CPT 29881 — Meniscectomy\nEstimated charge: ₹1,00,000\nESTIMATED TOTAL: ₹4,40,000"
    )
    document = structure_document(_recognized_result("surgeon_estimate.jpg", recognized_text))

    assert not document.validation[0].passed
    assert document.review_required
    assert any("does not match" in reason for reason in document.review_reasons)


def test_pt_invoice_preserves_missing_diagnosis_and_candidate_codes():
    recognized_text = (
        "Patient: Priya Sen\n"
        "Physical Therapy Evaluation and Therapeutic Exercise\n"
        "No CPT code is stated on this invoice.\n"
        "No ICD-10 diagnosis code is stated on this invoice.\n"
        "TOTAL CHARGES: ₹30,000"
    )
    document = structure_document(_recognized_result("priya_pt_invoice.png", recognized_text))

    assert document.patient_name.value == "Priya Sen"
    assert document.service_description.value == "Physical Therapy Evaluation and Therapeutic Exercise"
    assert document.stated_total_rupees.value == 30000
    assert document.icd10_code.value is None
    assert document.icd10_code.source_type == EvidenceSource.MISSING
    assert {candidate.code.value for candidate in document.candidate_codes} == {"97161", "97110"}
    assert all(candidate.confirmation_status == "candidate" for candidate in document.candidate_codes)
    assert all(candidate.code.source_type == EvidenceSource.INFERRED for candidate in document.candidate_codes)
    assert document.review_required


def test_low_confidence_extraction_keeps_confidence_and_requires_review():
    text = "Patient: Aarav Sen\nCPT 29888 — ACL reconstruction\nEstimated charge: ₹3,50,000"
    document = structure_document(
        _recognized_result("surgeon_estimate.jpg", text, confidence=42.0, status="needs_review")
    )

    assert document.review_required
    assert document.patient_name.confidence == 42.0
    assert document.patient_name.source_filename == "surgeon_estimate.jpg"
    assert document.line_items[0].cpt_code.confidence == 42.0
    assert any("confidence" in reason for reason in document.review_reasons)


def test_every_populated_field_has_source_page_and_evidence():
    text = (
        "Patient: Aarav Sen\nCPT 29888 — ACL reconstruction\nEstimated charge: ₹3,50,000\n"
        "ESTIMATED TOTAL: ₹3,50,000"
    )
    document = structure_document(_recognized_result("surgeon_estimate.jpg", text, confidence=88.0))
    serialized = document.model_dump()

    def visit(value):
        if isinstance(value, dict):
            if "source_type" in value and value["source_type"] != "missing":
                assert value["source_filename"]
                assert value["page_number"] == 1
                assert value["evidence_text"]
            for nested in value.values():
                visit(nested)
        elif isinstance(value, list):
            for nested in value:
                visit(nested)

    visit(serialized)


def test_mri_and_pt_documents_emit_inferred_icd10_candidates_without_auto_confirming():
    mri_bytes = (ROOT / "mock_data/inputs/aarav_mri_report.pdf").read_bytes()
    mri_doc = structure_document(extract_document_text("aarav_mri_report.pdf", mri_bytes))

    assert mri_doc.icd10_code.source_type == EvidenceSource.MISSING
    assert {item.code.value for item in mri_doc.candidate_icd10_codes} == {"S83.51-", "S83.2-"}
    assert all(item.code_system == "ICD-10" for item in mri_doc.candidate_icd10_codes)
    assert all(item.confirmation_status == "candidate" for item in mri_doc.candidate_icd10_codes)
    assert all(item.code.source_type == EvidenceSource.INFERRED for item in mri_doc.candidate_icd10_codes)
    assert all(item.code.source_filename == "aarav_mri_report.pdf" for item in mri_doc.candidate_icd10_codes)

    pt_text = (
        "Patient: Priya Sen\n"
        "Physical Therapy Evaluation and Therapeutic Exercise\n"
        "No ICD-10 diagnosis code is stated on this invoice.\n"
        "TOTAL CHARGES: ₹30,000"
    )
    pt_doc = structure_document(_recognized_result("priya_pt_invoice.png", pt_text))
    assert pt_doc.icd10_code.source_type == EvidenceSource.MISSING
    assert {item.code.value for item in pt_doc.candidate_icd10_codes} == {"M54.50", "G89.29"}
    assert all(item.confirmation_status == "candidate" for item in pt_doc.candidate_icd10_codes)
    assert all(item.code.source_type == EvidenceSource.INFERRED for item in pt_doc.candidate_icd10_codes)
    assert {item.code.value for item in pt_doc.candidate_codes} == {"97161", "97110"}
