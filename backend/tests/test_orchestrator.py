"""Unit tests for the conditional agent orchestrator."""

import uuid

from backend.agents.orchestrator import run_case_workflow
from backend.models.state import CaseState


def test_happy_path_orchestration():
    state = CaseState(case_id=str(uuid.uuid4()), run_id=str(uuid.uuid4()))
    out = run_case_workflow(state)
    assert out.status == "completed"
    assert len(out.cob_decisions) == 2
    assert out.calculations[0]["primary"]["payment_paise"] == 35200000
    assert out.calculations[0]["secondary"]["payment_paise"] == 9800000
    assert out.calculations[0]["patient_responsibility_paise"] == 0
    assert out.calculations[1]["status"] == "estimated"
    assert out.calculations[1]["primary"]["payment_paise"] == 2100000
    assert out.calculations[1]["secondary"]["payment_paise"] == 900000
    assert out.calculations[1]["patient_responsibility_paise"] == 0
    assert len(out.preauth) == 2
    assert all(p["status"] == "draft" for p in out.preauth)


def test_total_mismatch_raises_hitl_checkpoint():
    state = CaseState(case_id=str(uuid.uuid4()), run_id=str(uuid.uuid4()))
    out = run_case_workflow(state, simulate_total_mismatch=True)
    assert out.status == "awaiting_human"
    assert len(out.human_checkpoints) == 1
    assert out.human_checkpoints[0].type == "EXTRACTION_VERIFY"
