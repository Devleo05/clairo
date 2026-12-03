"""Case management and agent orchestration API endpoints."""

from __future__ import annotations

from typing import Any, Dict, Optional
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.agents.orchestrator import run_case_workflow
from backend.models.state import CaseState
from backend.services.outputs import build_audio_briefing_transcript, build_preauth_letter_text

router = APIRouter(prefix="/api/cases", tags=["cases"])

_CASES: Dict[str, CaseState] = {}


class CreateCaseRequest(BaseModel):
    user_query: str = ""


class ResolveCheckpointRequest(BaseModel):
    resolution: Dict[str, Any]


@router.post("", status_code=201)
def create_case(req: CreateCaseRequest):
    case_id = str(uuid.uuid4())
    state = CaseState(case_id=case_id, run_id=str(uuid.uuid4()), user_query=req.user_query)
    _CASES[case_id] = state
    return {"case_id": case_id, "status": state.status}


@router.post("/{case_id}/run")
def run_case(
    case_id: str,
    simulate_low_confidence: bool = False,
    simulate_total_mismatch: bool = False,
):
    if case_id not in _CASES:
        raise HTTPException(status_code=404, detail="Case not found")
    state = run_case_workflow(
        _CASES[case_id],
        simulate_low_confidence=simulate_low_confidence,
        simulate_total_mismatch=simulate_total_mismatch,
    )
    _CASES[case_id] = state
    return state.model_dump()


@router.get("/{case_id}")
def get_case(case_id: str):
    if case_id not in _CASES:
        raise HTTPException(status_code=404, detail="Case not found")
    return _CASES[case_id].model_dump()


@router.post("/{case_id}/checkpoints/{checkpoint_id}/resolve")
def resolve_checkpoint(case_id: str, checkpoint_id: str, req: ResolveCheckpointRequest):
    if case_id not in _CASES:
        raise HTTPException(status_code=404, detail="Case not found")
    state = _CASES[case_id]
    for cp in state.human_checkpoints:
        if cp.checkpoint_id == checkpoint_id:
            cp.status = "resolved"
            cp.resolution = req.resolution
            state.status = "running"
            return {"status": "resolved", "checkpoint_id": checkpoint_id}
    raise HTTPException(status_code=404, detail="Checkpoint not found")


@router.get("/{case_id}/letters/{insurer}")
def get_preauth_letter(case_id: str, insurer: str):
    if case_id not in _CASES:
        raise HTTPException(status_code=404, detail="Case not found")
    state = _CASES[case_id]
    match = next((p for p in state.preauth if p["insurer"].lower() == insurer.lower()), None)
    if not match:
        raise HTTPException(status_code=404, detail=f"No pre-auth draft for {insurer}")
    content = build_preauth_letter_text(
        insurer=match["insurer"],
        designation=match["coverage_designation"],
        patient_name="Aarav Sen",
        estimated_total_paise=45000000,
        missing_fields=match.get("missing_fields", []),
    )
    return {"insurer": match["insurer"], "status": match["status"], "content": content}


@router.get("/{case_id}/audio")
def get_audio_briefing(case_id: str):
    if case_id not in _CASES:
        raise HTTPException(status_code=404, detail="Case not found")
    state = _CASES[case_id]
    if len(state.calculations) < 2:
        raise HTTPException(status_code=400, detail="Calculations not yet available")
    transcript = build_audio_briefing_transcript(state.calculations[0], state.calculations[1])
    return {"transcript": transcript, "audio_available": False}
