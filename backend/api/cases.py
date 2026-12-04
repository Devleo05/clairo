"""Case management and agent orchestration API endpoints."""

from __future__ import annotations

import base64
from typing import Any, Dict, Optional
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel

from backend.agents.orchestrator import run_case_workflow
from backend.models.state import AuditEvent, CaseState
from backend.services.outputs import build_audio_briefing_response, build_preauth_letter_pdf, build_preauth_letter_text
from backend.services.document_structuring import structure_document
from backend.services.extraction import (
    MAX_UPLOAD_FILES,
    MAX_UPLOAD_FILE_BYTES,
    MAX_UPLOAD_TOTAL_BYTES,
    extract_document_text,
    validate_upload,
)

router = APIRouter(prefix="/api/cases", tags=["cases"])
ROOT = Path(__file__).resolve().parents[2]

_CASES: Dict[str, CaseState] = {}


class CreateCaseRequest(BaseModel):
    user_query: str = ""


class ResolveCheckpointRequest(BaseModel):
    resolution: Dict[str, Any]


@router.get("/demo/query")
def get_demo_query():
    """Return the provided demo request so the dashboard does not duplicate it."""
    query_path = ROOT / "mock_data" / "inputs" / "user_query.txt"
    try:
        query = query_path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Demo query file is unavailable") from exc
    if not query:
        raise HTTPException(status_code=500, detail="Demo query file is empty")
    return {"user_query": query}


@router.post("", status_code=201)
def create_case(req: CreateCaseRequest):
    case_id = str(uuid.uuid4())
    state = CaseState(case_id=case_id, run_id=str(uuid.uuid4()), user_query=req.user_query)
    _CASES[case_id] = state
    return {"case_id": case_id, "status": state.status}


@router.post("/{case_id}/documents", status_code=201)
async def upload_documents(case_id: str, files: list[UploadFile] = File(...)):
    """Validate and structure uploaded documents; raw bytes are not retained."""
    if case_id not in _CASES:
        raise HTTPException(status_code=404, detail="Case not found")
    if not files:
        raise HTTPException(status_code=400, detail="At least one document is required")
    if len(files) > MAX_UPLOAD_FILES:
        raise HTTPException(
            status_code=413,
            detail="Upload at most {} files per case request".format(MAX_UPLOAD_FILES),
        )

    state = _CASES[case_id]
    validated_uploads = []
    total_bytes = 0
    for uploaded in files:
        filename = Path(uploaded.filename or "upload").name
        content = await uploaded.read(MAX_UPLOAD_FILE_BYTES + 1)
        try:
            mime_type, sha256 = validate_upload(filename, content)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="{}: {}".format(filename, exc)) from exc
        total_bytes += len(content)
        if total_bytes > MAX_UPLOAD_TOTAL_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Combined upload exceeds the 20 MB per-request limit",
            )
        validated_uploads.append((filename, content, mime_type, sha256))

    added = []
    for filename, content, mime_type, sha256 in validated_uploads:
        extracted = extract_document_text(filename, content)
        structured = structure_document(extracted).model_dump(mode="json")
        record = {
            **structured,
            "mime_type": mime_type,
            "sha256": sha256,
        }
        state.documents = [doc for doc in state.documents if doc.get("source_filename") != filename]
        state.documents.append(record)
        state.audit.append(AuditEvent(
            node="document_intake",
            event_type="validation",
            details="Validated and structured {} ({}, {})".format(filename, mime_type, extracted["status"]),
        ))
        added.append({
            "source_filename": filename,
            "document_type": structured["document_type"],
            "extraction_status": structured["extraction_status"],
            "review_required": structured["review_required"],
        })

    _CASES[case_id] = state
    return {"case_id": case_id, "documents": added}


@router.post("/{case_id}/run")
def run_case(
    case_id: str,
    simulate_low_confidence: bool = False,
    simulate_total_mismatch: bool = False,
    mock_insurer_scenario: Optional[str] = None,
):
    if case_id not in _CASES:
        raise HTTPException(status_code=404, detail="Case not found")
    state = run_case_workflow(
        _CASES[case_id],
        simulate_low_confidence=simulate_low_confidence,
        simulate_total_mismatch=simulate_total_mismatch,
        mock_insurer_scenario=mock_insurer_scenario,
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
            state.audit.append(AuditEvent(
                node="human_review",
                event_type="human_action",
                details="Resolved {} checkpoint".format(cp.type),
            ))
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
    claim = next((item for item in state.claims if item.get("claim_id") == "CLM-AARAV-ACL"), {})
    params = _preauth_document_parameters(state, claim, match)
    content = build_preauth_letter_text(
        insurer=match["insurer"], **params,
    )
    return {"insurer": match["insurer"], "status": match["status"], "content": content}


def _preauth_document_parameters(state: CaseState, claim: Dict[str, Any], match: Dict[str, Any]) -> Dict[str, Any]:
    findings = claim.get("diagnoses")
    if findings and isinstance(findings[0], dict):
        findings = [item.get("text", "MISSING") for item in findings]
    if findings is None:
        findings = ["Complete tear of the anterior cruciate ligament (ACL)", "Medial meniscus tear"]
    line_items = claim.get("line_items")
    if line_items is None:
        line_items = [
            {"code": "29888", "description": "Arthroscopically aided ACL reconstruction", "amount_rupees": 350000},
            {"code": "29881", "description": "Arthroscopy, knee, surgical; with meniscectomy", "amount_rupees": 100000},
        ]
    return {
        "designation": match["coverage_designation"],
        "patient_name": claim.get("patient") or "Aarav Sen",
        "estimated_total_paise": claim.get("billed_paise"),
        "missing_fields": match.get("missing_fields", []),
        "findings": findings,
        "line_items": line_items,
    }


@router.get("/{case_id}/letters/{insurer}/pdf")
def download_preauth_letter_pdf(case_id: str, insurer: str):
    if case_id not in _CASES:
        raise HTTPException(status_code=404, detail="Case not found")
    state = _CASES[case_id]
    match = next((item for item in state.preauth if item["insurer"].lower() == insurer.lower()), None)
    if not match:
        raise HTTPException(status_code=404, detail="No pre-auth draft for {}".format(insurer))
    claim = next((item for item in state.claims if item.get("claim_id") == "CLM-AARAV-ACL"), {})
    pdf_bytes = build_preauth_letter_pdf(
        insurer=match["insurer"], **_preauth_document_parameters(state, claim, match)
    )
    filename = "aarav-preauth-{}-draft.pdf".format(match["insurer"].lower())
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="{}"'.format(filename)},
    )


@router.get("/{case_id}/audio")
def get_audio_briefing(case_id: str, request: Request):
    if case_id not in _CASES:
        raise HTTPException(status_code=404, detail="Case not found")
    state = _CASES[case_id]
    if len(state.calculations) < 2:
        raise HTTPException(status_code=400, detail="Calculations not yet available")
    provider = getattr(request.app.state, "tts_provider", None)
    result = build_audio_briefing_response(
        state.calculations[0], state.calculations[1], provider=provider
    )
    audio_data = result.pop("audio_data")
    if audio_data is not None:
        result["audio_data"] = base64.b64encode(audio_data).decode("ascii")
    else:
        result["audio_data"] = None
    return result
