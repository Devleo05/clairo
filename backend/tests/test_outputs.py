"""Unit tests for pre-auth letter and audio briefing generators."""

import uuid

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
