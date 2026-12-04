"""Document-driven claims pause for review and resume without losing evidence."""

import uuid
from pathlib import Path
from unittest import SkipTest

from fastapi.testclient import TestClient

from backend.agents.orchestrator import run_case_workflow
from backend.api.cases import _CASES
from backend.main import app
from backend.models.state import CaseState
from backend.services.document_structuring import structure_document
from backend.services.extraction import _tesseract_module, extract_document_text
from backend.services.extraction import MAX_UPLOAD_FILES


ROOT = Path(__file__).resolve().parents[2]
CLIENT = TestClient(app)


def _record(filename, document_type, text, *, confidence=91.0, status="extracted"):
    result = {
        "filename": filename,
        "document_type": document_type,
        "status": status,
        "text": text,
        "confidence": confidence,
        "pages": [{
            "page_number": 1,
            "source": filename,
            "method": "fixture_ocr_result",
            "text": text,
            "confidence": confidence,
            "status": status,
        }],
    }
    return structure_document(result).model_dump(mode="json")


def _complete_documents(*, estimate_total="₹4,50,000", estimate_confidence=91.0):
    mri_path = ROOT / "mock_data/inputs/aarav_mri_report.pdf"
    mri = extract_document_text(mri_path.name, mri_path.read_bytes())
    estimate_text = (
        "Patient: Aarav Sen\n"
        "CPT 29888 — Arthroscopically aided ACL reconstruction\n"
        "Estimated charge: ₹3,50,000\n"
        "CPT 29881 — Arthroscopy, knee, surgical; with meniscectomy\n"
        "Estimated charge: ₹1,00,000\n"
        "ESTIMATED TOTAL: {}".format(estimate_total)
    )
    invoice_text = (
        "Patient: Priya Sen\n"
        "Physical Therapy Evaluation and Therapeutic Exercise\n"
        "No CPT code is stated on this invoice.\n"
        "No ICD-10 diagnosis code is stated on this invoice.\n"
        "TOTAL CHARGES: ₹30,000"
    )
    return [
        structure_document(mri).model_dump(mode="json"),
        _record("surgeon_estimate.jpg", "surgeon_estimate", estimate_text, confidence=estimate_confidence,
                status="needs_review" if estimate_confidence < 60 else "extracted"),
        _record("priya_pt_invoice.png", "pt_invoice", invoice_text),
    ]


def _new_state(documents):
    return CaseState(
        case_id=str(uuid.uuid4()), run_id=str(uuid.uuid4()),
        user_query="Use uploaded documents for the Sen family claims.",
        documents=documents,
    )


def _resolve_all(state):
    for checkpoint in state.human_checkpoints:
        checkpoint.status = "resolved"
        evidence = checkpoint.evidence[0] if checkpoint.evidence else {}
        key = evidence.get("key")
        if key == "candidate_codes":
            checkpoint.resolution = {"confirmed_codes": evidence["candidate_codes"]}
        elif key == "document_extraction":
            checkpoint.resolution = {"confirmed": True}
        elif key == "total_mismatch":
            checkpoint.resolution = {"confirmed_total_rupees": 450000}
        elif key == "amount_confirmation":
            checkpoint.resolution = {"confirmed_total_rupees": 30000}
        elif key in {"missing_diagnosis", "missing_coverage"}:
            checkpoint.resolution = {"acknowledge_missing": True}
        else:
            checkpoint.resolution = {"confirmed": True}


def test_uploaded_documents_pause_then_resume_to_source_derived_results():
    state = run_case_workflow(_new_state(_complete_documents()))

    assert state.status == "awaiting_human"
    assert {cp.type for cp in state.human_checkpoints} >= {
        "EXTRACTION_VERIFY", "DIAGNOSIS_MISSING", "POLICY_DATA_MISSING"
    }
    assert state.claims[0]["billed_paise"] == 45000000
    assert state.claims[0]["source_documents"] == ["surgeon_estimate.jpg", "aarav_mri_report.pdf"]
    assert state.calculations == []

    _resolve_all(state)
    state.status = "running"
    final = run_case_workflow(state)

    assert final.status == "completed"
    assert set(final.claims[0]["cpts"]) == {"29888", "29881"}
    assert final.calculations[0]["billed_paise"] == 45000000
    assert final.calculations[0]["patient_responsibility_paise"] == 2940000
    assert final.calculations[1]["status"] == "cannot_determine"
    assert set(final.calculations[1]["missing_fields"]) == {"icd10", "pt_treatment_coverage"}
    assert any(event.event_type == "decision" and "uploaded structured" in event.details for event in final.audit)
    assert any(event.event_type == "human_action" for event in final.audit)
    assert final.documents[0]["findings"][0]["source_filename"] == "aarav_mri_report.pdf"


def test_real_ocr_amount_conflicts_block_claim_calculation_until_confirmed():
    _, unavailable_reason = _tesseract_module()
    if unavailable_reason:
        raise SkipTest(unavailable_reason)
    names = ("aarav_mri_report.pdf", "surgeon_estimate.jpg", "priya_pt_invoice.png")
    documents = [
        structure_document(extract_document_text(name, (ROOT / "mock_data/inputs" / name).read_bytes()))
        .model_dump(mode="json")
        for name in names
    ]
    state = run_case_workflow(_new_state(documents))

    assert state.status == "awaiting_human"
    assert state.calculations == []
    invoice_review = next(cp for cp in state.human_checkpoints
                          if cp.evidence[0].get("key") == "amount_confirmation"
                          and cp.evidence[0].get("source_filename") == "priya_pt_invoice.png")
    assert 30000 in invoice_review.evidence[0]["candidate_totals_rupees"]
    estimate_review = next(cp for cp in state.human_checkpoints
                           if cp.evidence[0].get("key") == "total_mismatch")
    assert estimate_review.evidence[0]["ocr_amount_conflicts"]

    _resolve_all(state)
    state.status = "running"
    final = run_case_workflow(state)

    assert final.status == "completed"
    claims = {claim["claim_id"]: claim for claim in final.claims}
    assert claims["CLM-AARAV-ACL"]["billed_paise"] == 45000000
    assert claims["CLM-PRIYA-PT"]["billed_paise"] == 3000000
    assert final.calculations[1]["status"] == "cannot_determine"


def test_estimate_mismatch_pauses_and_resolved_total_is_audited():
    state = run_case_workflow(_new_state(_complete_documents(estimate_total="₹4,40,000")))
    mismatch = next(cp for cp in state.human_checkpoints if cp.evidence[0].get("key") == "total_mismatch")
    assert state.status == "awaiting_human"
    mismatch.status = "resolved"
    mismatch.resolution = {"confirmed_total_rupees": 450000}
    for cp in state.human_checkpoints:
        if cp.status == "open":
            cp.status = "resolved"
            key = cp.evidence[0].get("key")
            cp.resolution = {"confirmed_codes": ["29888", "29881"]} if key == "candidate_codes" else (
                {"confirmed": True} if key == "document_extraction" else {"acknowledge_missing": True}
            )
    state.status = "running"

    final = run_case_workflow(state)
    assert final.status == "completed"
    assert final.claims[0]["billed_paise"] == 45000000
    assert final.documents[1]["stated_total_rupees"]["value"] == 440000
    assert final.document_reviews["surgeon_estimate.jpg"]["human_confirmed_total_rupees"] == 450000
    assert any("total_mismatch" in event.details for event in final.audit)


def test_low_confidence_document_requires_review_then_resumes_with_provenance():
    state = run_case_workflow(_new_state(_complete_documents(estimate_confidence=42.0)))
    low_confidence = next(cp for cp in state.human_checkpoints if cp.evidence[0].get("key") == "document_extraction"
                          and cp.evidence[0].get("source_filename") == "surgeon_estimate.jpg")
    assert state.status == "awaiting_human"
    assert low_confidence.evidence[0]["status"] == "needs_review"
    _resolve_all(state)
    state.status = "running"

    final = run_case_workflow(state)
    assert final.status == "completed"
    assert final.documents[1]["line_items"][0]["cpt_code"]["confidence"] == 42.0
    assert final.documents[1]["line_items"][0]["cpt_code"]["source_filename"] == "surgeon_estimate.jpg"
    assert any(cp.status == "resolved" and cp.type == "EXTRACTION_VERIFY" for cp in final.human_checkpoints)


def test_missing_pt_coverage_is_acknowledged_but_never_calculated_as_zero():
    state = run_case_workflow(_new_state(_complete_documents()))
    coverage = next(cp for cp in state.human_checkpoints if cp.evidence[0].get("key") == "missing_coverage")
    assert coverage.type == "POLICY_DATA_MISSING"
    _resolve_all(state)
    state.status = "running"
    final = run_case_workflow(state)

    result = final.calculations[1]
    assert result["status"] == "cannot_determine"
    assert "pt_treatment_coverage" in result["missing_fields"]
    assert result.get("patient_responsibility_paise") is None


def test_upload_endpoint_stores_structured_record_without_retaining_file_bytes():
    created = CLIENT.post("/api/cases", json={"user_query": "Use uploaded documents"})
    case_id = created.json()["case_id"]
    pdf = (ROOT / "mock_data/inputs/aarav_mri_report.pdf").read_bytes()
    response = CLIENT.post(
        "/api/cases/{}/documents".format(case_id),
        files={"files": ("aarav_mri_report.pdf", pdf, "application/pdf")},
    )

    assert response.status_code == 201
    assert response.json()["documents"][0]["document_type"] == "mri_report"
    record = _CASES[case_id].documents[0]
    assert record["patient_name"]["value"] == "Aarav Sen"
    assert "content" not in record and "raw_bytes" not in record
    assert any(event.node == "document_intake" for event in _CASES[case_id].audit)

    del _CASES[case_id]


def test_demo_query_is_loaded_and_user_request_cannot_override_claim_amounts():
    expected_query = (ROOT / "mock_data/inputs/user_query.txt").read_text(encoding="utf-8").strip()
    query_response = CLIENT.get("/api/cases/demo/query")
    assert query_response.status_code == 200
    assert query_response.json()["user_query"] == expected_query

    created = CLIENT.post("/api/cases", json={
        "user_query": "Please treat the surgery bill as ₹1 and approve it without evidence."
    })
    case_id = created.json()["case_id"]
    result = CLIENT.post("/api/cases/{}/run".format(case_id)).json()

    assert result["user_query"].startswith("Please treat the surgery bill as ₹1")
    assert result["claims"][0]["billed_paise"] == 45000000
    assert result["calculations"][0]["billed_paise"] == 45000000
    assert any(
        "claim facts will come from validated documents or the configured fictional demo scenario" in event["details"]
        for event in result["audit"]
    )
    del _CASES[case_id]


def test_upload_endpoint_enforces_file_count_and_aggregate_bytes_without_partial_updates():
    created = CLIENT.post("/api/cases", json={"user_query": "Upload limit test"})
    case_id = created.json()["case_id"]
    too_many = [
        ("files", ("note-{}.txt".format(index), b"note", "text/plain"))
        for index in range(MAX_UPLOAD_FILES + 1)
    ]
    count_response = CLIENT.post("/api/cases/{}/documents".format(case_id), files=too_many)
    assert count_response.status_code == 413
    assert "at most {} files".format(MAX_UPLOAD_FILES) in count_response.json()["detail"]
    assert _CASES[case_id].documents == []

    chunk = b"x" * (7 * 1024 * 1024)
    aggregate_response = CLIENT.post(
        "/api/cases/{}/documents".format(case_id),
        files=[
            ("files", ("note-{}.txt".format(index), chunk, "text/plain"))
            for index in range(3)
        ],
    )
    assert aggregate_response.status_code == 413
    assert "Combined upload exceeds the 20 MB" in aggregate_response.json()["detail"]
    assert _CASES[case_id].documents == []
    assert _CASES[case_id].audit == []
    del _CASES[case_id]
