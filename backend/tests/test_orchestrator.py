"""Unit tests for the conditional agent orchestrator."""

import uuid

from backend.agents.orchestrator import run_case_workflow
from backend.models.state import CaseState


def test_happy_path_orchestration():
    state = CaseState(case_id=str(uuid.uuid4()), run_id=str(uuid.uuid4()))
    out = run_case_workflow(state)
    assert out.status == "completed"
    assert len(out.cob_decisions) == 2
    assert out.calculations[0]["patient_responsibility_paise"] == 2940000
    assert out.calculations[1]["status"] == "cannot_determine"
    assert len(out.preauth) == 2
    assert all(p["status"] == "draft" for p in out.preauth)
    assert all(p["mock_submission"]["status"] == "pending" for p in out.preauth)
    assert all(p["mock_submission"]["status_source"] == "mock_insurer_api" for p in out.preauth)
    assert {item["insurer"] for item in out.mock_insurer_eligibility} == {"Insurer1", "Insurer2"}
    assert any(event.node == "mock_insurer_api" and event.event_type == "tool_call" for event in out.audit)


def test_mock_preauth_rejection_is_reported_from_endpoint_status():
    state = CaseState(case_id=str(uuid.uuid4()), run_id=str(uuid.uuid4()))
    out = run_case_workflow(state, mock_insurer_scenario="rejected")

    assert out.status == "completed"
    assert all(p["status"] == "draft" for p in out.preauth)
    assert all(p["mock_submission"]["status"] == "rejected" for p in out.preauth)
    assert all(p["mock_submission"]["status_source"] == "mock_insurer_api" for p in out.preauth)


def test_mock_insurer_timeout_pauses_then_resumes_after_human_review():
    state = CaseState(case_id=str(uuid.uuid4()), run_id=str(uuid.uuid4()))
    paused = run_case_workflow(state, mock_insurer_scenario="timeout")

    assert paused.status == "awaiting_human"
    assert paused.calculations == []
    checkpoint = paused.human_checkpoints[-1]
    assert checkpoint.evidence[0]["key"] == "insurer_api_unavailable"
    assert checkpoint.evidence[0]["stage"] == "policy_verification"
    assert checkpoint.evidence[0]["retryable"] is True

    checkpoint.status = "resolved"
    checkpoint.resolution = {"retry_confirmed": True}
    paused.status = "running"
    resumed = run_case_workflow(paused)
    assert resumed.status == "completed"
    assert len(resumed.calculations) == 2


def test_preauth_timeout_preserves_drafts_and_retries_submission():
    state = CaseState(case_id=str(uuid.uuid4()), run_id=str(uuid.uuid4()))
    paused = run_case_workflow(state, mock_insurer_scenario="preauth_timeout")

    assert paused.status == "awaiting_human"
    assert len(paused.calculations) == 2
    assert paused.preauth[0]["status"] == "draft"
    assert paused.preauth[0]["mock_submission"]["status"] == "unavailable"
    assert paused.human_checkpoints[-1].evidence[0]["stage"] == "preauth_submission"

    paused.human_checkpoints[-1].status = "resolved"
    paused.human_checkpoints[-1].resolution = {"retry_confirmed": True}
    paused.status = "running"
    resumed = run_case_workflow(paused)
    assert resumed.status == "completed"
    assert all(p["mock_submission"]["status"] == "pending" for p in resumed.preauth)


def test_total_mismatch_raises_hitl_checkpoint():
    state = CaseState(case_id=str(uuid.uuid4()), run_id=str(uuid.uuid4()))
    out = run_case_workflow(state, simulate_total_mismatch=True)
    assert out.status == "awaiting_human"
    assert len(out.human_checkpoints) == 1
    assert out.human_checkpoints[0].type == "EXTRACTION_VERIFY"
