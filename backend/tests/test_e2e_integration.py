"""End-to-end integration and failure-injection tests for DuCO-Agent."""

import uuid

from backend.agents.orchestrator import run_case_workflow
from backend.models.state import CaseState
from backend.services.outputs import build_audio_briefing_transcript, build_preauth_letter_text


def test_e2e_low_confidence_retry_then_hitl_resume():
    state = CaseState(case_id=str(uuid.uuid4()), run_id=str(uuid.uuid4()))

    # 3 retries -> awaits human
    s1 = run_case_workflow(state, simulate_low_confidence=True)
    s2 = run_case_workflow(s1, simulate_low_confidence=True)
    s3 = run_case_workflow(s2, simulate_low_confidence=True)
    assert s3.status == "awaiting_human"
    assert s3.retry_counters["extraction"] == 3
    assert s3.human_checkpoints[0].type == "EXTRACTION_VERIFY"

    # Human resolves checkpoint -> resume -> completed
    s3.human_checkpoints[0].status = "resolved"
    s3.human_checkpoints[0].resolution = {"confirmed": True}
    s3.status = "running"
    final = run_case_workflow(s3, simulate_low_confidence=False)
    assert final.status == "completed"
    assert final.calculations[0]["secondary"]["payment_paise"] == 9800000
    assert final.calculations[0]["patient_responsibility_paise"] == 0
    assert final.calculations[1]["status"] == "estimated"
    assert final.calculations[1]["patient_responsibility_paise"] == 0

    letter = build_preauth_letter_text(
        insurer=final.preauth[0]["insurer"],
        designation=final.preauth[0]["coverage_designation"],
        patient_name="Aarav Sen",
        estimated_total_paise=45000000,
        missing_fields=final.preauth[0]["missing_fields"],
    )
    assert "DRAFT" in letter and "MISSING" in letter

    transcript = build_audio_briefing_transcript(final.calculations[0], final.calculations[1])
    assert "₹98,000" in transcript and "₹21,000" in transcript and "₹9,000" in transcript and "₹0" in transcript
