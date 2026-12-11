"""Unit tests for pre-auth letter and audio briefing generators."""

import uuid
import base64
from io import BytesIO
import wave

import fitz
from fastapi.testclient import TestClient

from backend.api.cases import _CASES
from backend.main import app
from backend.agents.orchestrator import run_case_workflow
from backend.models.state import CaseState
from backend.services.outputs import (
    SynthesizedAudio,
    build_audio_briefing_response,
    build_audio_briefing_transcript,
    build_preauth_letter_text,
)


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
    assert "₹3,52,000" in transcript
    assert "₹98,000" in transcript
    assert "₹21,000" in transcript
    assert "₹9,000" in transcript
    assert "₹0" in transcript


def test_audio_briefing_without_provider_returns_transcript_only_metadata():
    state = run_case_workflow(CaseState(case_id=str(uuid.uuid4()), run_id=str(uuid.uuid4())))
    result = build_audio_briefing_response(state.calculations[0], state.calculations[1])

    assert result["transcript_available"] is True
    assert "₹98,000" in result["transcript"]
    assert "₹0" in result["transcript"]
    assert result["audio_available"] is False
    assert result["audio_mime_type"] is None
    assert result["audio_data"] is None
    assert "Local speech is disabled" in result["audio_reason"]


def test_audio_endpoint_without_provider_does_not_claim_audio_exists():
    client = TestClient(app)
    case_id = client.post("/api/cases", json={"user_query": "Transcript-only response"}).json()["case_id"]
    assert client.post("/api/cases/{}/run".format(case_id)).status_code == 200
    response = client.get("/api/cases/{}/audio".format(case_id))
    result = response.json()

    assert response.status_code == 200
    assert result["transcript_available"] is True
    assert result["audio_available"] is False
    assert result["audio_data"] is None
    assert result["audio_reason"]
    assert "₹98,000" in result["transcript"]
    assert "₹0" in result["transcript"]

    del _CASES[case_id]


def test_injected_mock_tts_provider_returns_audio_payload_and_metadata():
    client = TestClient(app)
    case_id = client.post("/api/cases", json={"user_query": "Test mock TTS"}).json()["case_id"]
    assert client.post("/api/cases/{}/run".format(case_id)).status_code == 200
    audio_buffer = BytesIO()
    with wave.open(audio_buffer, "wb") as audio_file:
        audio_file.setnchannels(1)
        audio_file.setsampwidth(2)
        audio_file.setframerate(8000)
        audio_file.writeframes(b"\x00\x00" * 80)

    class MockProvider:
        transcript = None

        def synthesize(self, transcript):
            self.transcript = transcript
            return SynthesizedAudio(audio_buffer.getvalue(), "audio/wav", "wav")

    provider = MockProvider()
    app.state.tts_provider = provider
    try:
        response = client.get("/api/cases/{}/audio".format(case_id))
    finally:
        del app.state.tts_provider
        del _CASES[case_id]

    result = response.json()
    assert response.status_code == 200
    assert result["audio_available"] is True
    assert result["audio_mime_type"] == "audio/wav"
    assert result["audio_format"] == "wav"
    decoded = base64.b64decode(result["audio_data"])
    assert decoded.startswith(b"RIFF") and decoded[8:12] == b"WAVE"
    assert result["transcript"] == provider.transcript
    assert "₹98,000" in result["transcript"]
    assert "₹0" in result["transcript"]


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
        expected_holder = "Priya Sen" if insurer == "Insurer1" else "Aarav Sen"
        assert f"Policyholder (fictional): {expected_holder}" in text
        assert "MRI evidence source: Sen scenario MRI fixture" in text
        assert "Clinical rationale" in text and "Independent treating-clinician justification" in text
        assert "Complete tear of the anterior cruciate ligament (ACL)" in text
        assert "Medial meniscus tear" in text
        assert "29888" in text and "INR 350,000" in text
        assert "29881" in text and "INR 100,000" in text
        assert "Estimated total: INR 450,000" in text
        assert all(field in text for field in ("ICD-10", "Member ID", "Treating surgeon", "Hospital"))
        assert "coverage determination, submission, or approval" in text

    del _CASES[case_id]


def test_preauth_letters_include_icd10_candidates_rationale_secondary_eob_and_signoff():
    from backend.services.outputs import build_preauth_letter_pdf

    findings = [
        "Complete tear of the anterior cruciate ligament (ACL)",
        "Medial meniscus tear",
    ]
    line_items = [
        {"code": "29888", "description": "Arthroscopically aided ACL reconstruction", "amount_rupees": 350000},
        {"code": "29881", "description": "Knee arthroscopy, with meniscectomy", "amount_rupees": 100000},
    ]
    candidates = [
        {"code": {"value": "S83.51-"}, "description": "Complete ACL tear (laterality unspecified)"},
        {"code": {"value": "S83.2-"}, "description": "Medial meniscus tear (laterality unspecified)"},
    ]

    secondary_text = build_preauth_letter_text(
        insurer="Insurer1",
        designation="secondary",
        patient_name="Aarav Sen",
        estimated_total_paise=45000000,
        missing_fields=["icd10", "surgeon", "hospital"],
        findings=findings,
        line_items=line_items,
        candidate_icd10_codes=candidates,
    )
    assert "ICD-10: MISSING" in secondary_text
    assert "CANDIDATE - REQUIRES CLINICIAN CONFIRMATION" in secondary_text
    assert "S83.51-" in secondary_text and "S83.2-" in secondary_text
    assert "CPT 29888" in secondary_text and "CPT 29881" in secondary_text
    assert "COB Prerequisite:" in secondary_text and "secondary_requires_primary_eob: true" in secondary_text

    primary_text = build_preauth_letter_text(
        insurer="Insurer2",
        designation="primary",
        patient_name="Aarav Sen",
        estimated_total_paise=45000000,
        missing_fields=["surgeon", "hospital"],
        findings=findings,
        line_items=line_items,
        confirmed_icd10_codes=["S83.511A", "S83.241A"],
    )
    assert "ICD-10 (human confirmed): S83.511A, S83.241A" in primary_text
    assert "COB Prerequisite:" not in primary_text

    pdf_bytes = build_preauth_letter_pdf(
        insurer="Insurer1",
        designation="secondary",
        patient_name="Aarav Sen",
        estimated_total_paise=45000000,
        missing_fields=["icd10", "surgeon", "hospital"],
        findings=findings,
        line_items=line_items,
        candidate_icd10_codes=candidates,
    )
    pdf = fitz.open(stream=pdf_bytes, filetype="pdf")
    pdf_text = "\n".join(page.get_text() for page in pdf)
    pdf.close()
    assert "DRAFT - NOT SUBMITTED - NOT APPROVED" in pdf_text
    assert "CANDIDATE - REQUIRES CLINICIAN CONFIRMATION" in pdf_text
    assert "COB Prerequisite:" in pdf_text
    assert "Clinician sign-off and attachment checklist" in pdf_text
    assert "Primary insurer EOB attached" in pdf_text
