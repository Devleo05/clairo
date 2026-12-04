"""Unit tests for pre-auth letter and audio briefing generators."""

import uuid

import fitz
from fastapi.testclient import TestClient

from backend.api.cases import _CASES
from backend.main import app
from backend.agents.orchestrator import run_case_workflow
from backend.models.state import CaseState
from backend.services.outputs import build_audio_briefing_transcript, build_preauth_letter_text


def test_preauth_letter_and_audio_transcript():
    state = run_case_workflow(CaseState(case_id=str(uuid.uuid4()), run_id=str(uuid.uuid4())))
    letter = build_preauth_letter_text(
        insurer="Insurer2",
        designation="primary",
        patient_name="Aarav Sen",
        estimated_total_paise=45000000,
        missing_fields=["icd10", "surgeon", "hospital"],
    )
    assert "DRAFT" in letter
    assert "MISSING" in letter
    assert "₹4,50,000" in letter

    transcript = build_audio_briefing_transcript(state.calculations[0], state.calculations[1])
    assert "₹29,400" in transcript
    assert "cannot be determined" in transcript


def test_insurer_pre_auth_pdf_contains_required_draft_details_and_headers():
    client = TestClient(app)
    created = client.post("/api/cases", json={"user_query": "Generate mock preauth drafts"})
    case_id = created.json()["case_id"]
    run = client.post("/api/cases/{}/run".format(case_id))
    assert run.status_code == 200

    for insurer, designation in (("Insurer1", "secondary"), ("Insurer2", "primary")):
        response = client.get("/api/cases/{}/letters/{}/pdf".format(case_id, insurer))
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert insurer.lower() in response.headers["content-disposition"]
        pdf = fitz.open(stream=response.content, filetype="pdf")
        text = "\n".join(page.get_text() for page in pdf)
        pdf.close()

        assert "PRE-AUTHORIZATION REQUEST" in text
        assert "DRAFT - NOT SUBMITTED - NOT APPROVED" in text
        assert insurer in text and designation.title() in text
        assert "Aarav Sen" in text
        assert "Complete tear of the anterior cruciate ligament (ACL)" in text
        assert "Medial meniscus tear" in text
        assert "29888" in text and "INR 350,000" in text
        assert "29881" in text and "INR 100,000" in text
        assert "Estimated total: INR 450,000" in text
        assert all(field in text for field in ("ICD-10", "Member ID", "Treating surgeon", "Hospital"))
        assert "coverage determination, submission, or approval" in text

    del _CASES[case_id]
