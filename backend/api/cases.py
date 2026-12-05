"""Case management and agent orchestration API endpoints."""

from __future__ import annotations

import base64
from typing import Any, Dict, Literal, Optional
from threading import Lock
import uuid

import fitz
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel

from backend.api.mock_insurers import PreauthRequest
from backend.services.insurers import InsurerClient, InsurerError
from backend.agents.orchestrator import run_case_workflow, valid_document_resolution
from backend.models.state import AuditEvent, CaseState
from backend.api.audio_voices import selected_voice
from backend.services.azure_speech import AzureSpeechProvider, is_bundled_demo
from backend.services.case_report import build_case_report, financial_summary
from backend.services.outputs import SpeechUnavailable, build_audio_briefing_response, build_preauth_letter_pdf, build_preauth_letter_text
from backend.services.document_structuring import structure_document
from backend.services.extraction import extract_document_text, validate_upload

router = APIRouter(prefix="/api/cases", tags=["cases"])

_CASES: Dict[str, CaseState] = {}
_CASE_WRITE_LOCK = Lock()
MAX_FILES = 4
MAX_TOTAL_BYTES = 25 * 1024 * 1024
MAX_PDF_PAGES = 20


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


@router.post("/{case_id}/documents", status_code=201)
async def upload_documents(case_id: str, files: list[UploadFile] = File(...)):
    """Validate and structure uploaded documents; raw bytes are not retained."""
    if case_id not in _CASES:
        raise HTTPException(status_code=404, detail="Case not found")
    if not files:
        raise HTTPException(status_code=400, detail="At least one document is required")

    state = _CASES[case_id]
    added = []
    records = []
    total_bytes = 0
    if len(files) > MAX_FILES:
        raise HTTPException(status_code=413, detail="Upload at most four files")
    for uploaded in files:
        filename = Path(uploaded.filename or "upload").name
        content = await uploaded.read(10 * 1024 * 1024 + 1)
        total_bytes += len(content)
        if total_bytes > MAX_TOTAL_BYTES:
            raise HTTPException(status_code=413, detail="Combined upload exceeds 25 MiB")
        try:
            mime_type, sha256 = validate_upload(filename, content)
            if mime_type == "application/pdf":
                with fitz.open(stream=content, filetype="pdf") as pdf:
                    if pdf.needs_pass or not 1 <= len(pdf) <= MAX_PDF_PAGES:
                        raise ValueError("PDF must be unlocked and contain 1 to 20 pages")
            if mime_type == "text/plain":
                transcript = content.decode("utf-8-sig").strip()
                if not transcript or "\x00" in transcript:
                    raise ValueError("Expected a nonempty UTF-8 transcript")
        except (ValueError, fitz.FileDataError) as exc:
            raise HTTPException(status_code=400, detail="{}: {}".format(filename, exc)) from exc

        extracted = extract_document_text(filename, content)
        structured = structure_document(extracted).model_dump(mode="json")
        record = {
            **structured,
            "mime_type": mime_type,
            "sha256": sha256,
        }
        if mime_type == "text/plain":
            record["document_type"] = "user_query"
            record["review_required"] = False
            record["transcript"] = transcript
        if record["document_type"] == "unknown":
            raise HTTPException(status_code=400, detail="Unrecognized document type")
        records.append(record)
        added.append({
            "source_filename": filename,
            "document_type": structured["document_type"],
            "extraction_status": structured["extraction_status"],
            "review_required": structured["review_required"],
        })

    with _CASE_WRITE_LOCK:
        state = _CASES[case_id]
        existing = {doc["source_filename"]: doc for doc in state.documents}
        combined = {**existing, **{record["source_filename"]: record for record in records}}
        if len(combined) > MAX_FILES:
            raise HTTPException(status_code=413, detail="A case accepts at most four files")
        types = [doc["document_type"] for doc in combined.values()]
        if len(types) != len(set(types)) or len({record["source_filename"] for record in records}) != len(records):
            raise HTTPException(status_code=400, detail="Provide one file per document type")
        if any(existing.get(record["source_filename"], {}).get("sha256") != record["sha256"] for record in records):
            state = CaseState(
                case_id=case_id, run_id=str(uuid.uuid4()), user_query=state.user_query,
                documents=list(combined.values()), audit=state.audit,
            )
            state.audit.append(AuditEvent(
                node="document_intake", event_type="validation",
                details="Accepted document upload and reset reviews and outputs for the new evidence",
            ))
            _CASES[case_id] = state
    return {"case_id": case_id, "documents": added}


@router.post("/{case_id}/run")
def run_case(
    case_id: str,
    simulate_low_confidence: bool = False,
    simulate_total_mismatch: bool = False,
    insurer_scenario: Literal["timeout", "error_500", "lapsed"] | None = None,
    assumption_mode: bool = False,
    deductible_model: Literal["per_member", "family_shared"] = "family_shared",
):
    if case_id not in _CASES:
        raise HTTPException(status_code=404, detail="Case not found")
    base = _CASES[case_id]
    state = run_case_workflow(
        base.model_copy(deep=True),
        simulate_low_confidence=simulate_low_confidence,
        simulate_total_mismatch=simulate_total_mismatch,
        insurer_scenario=insurer_scenario,
        assumption_mode=assumption_mode,
        deductible_model=deductible_model,
    )
    with _CASE_WRITE_LOCK:
        if _CASES[case_id] is not base:
            raise HTTPException(status_code=409, detail="Case changed during this run; reload and retry")
        _CASES[case_id] = state
    return _case_payload(state)


@router.get("/{case_id}")
def get_case(case_id: str):
    if case_id not in _CASES:
        raise HTTPException(status_code=404, detail="Case not found")
    return _case_payload(_CASES[case_id])


def _case_payload(state: CaseState) -> dict:
    return {**state.model_dump(), "financial_summary": financial_summary(state)}


@router.post("/{case_id}/checkpoints/{checkpoint_id}/resolve")
def resolve_checkpoint(case_id: str, checkpoint_id: str, req: ResolveCheckpointRequest):
    if case_id not in _CASES:
        raise HTTPException(status_code=404, detail="Case not found")
    with _CASE_WRITE_LOCK:
        state = _CASES[case_id].model_copy(deep=True)
        for cp in state.human_checkpoints:
            if cp.checkpoint_id == checkpoint_id:
                if cp.status != "open":
                    raise HTTPException(status_code=409, detail="Checkpoint is already resolved")
                if not valid_document_resolution(state, cp, req.resolution):
                    raise HTTPException(status_code=422, detail="Resolution does not match the checkpoint evidence")
                cp.status = "resolved"
                cp.resolution = req.resolution
                state.status = "running"
                state.audit.append(AuditEvent(
                    node="human_review",
                    event_type="human_action",
                    details="Resolved {} checkpoint".format(cp.type),
                ))
                _CASES[case_id] = state
                return {"status": "resolved", "checkpoint_id": checkpoint_id}
        raise HTTPException(status_code=404, detail="Checkpoint not found")


def _released_case(case_id: str) -> CaseState:
    state = _CASES.get(case_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Case not found")
    if state.status != "completed" or state.current_node != "done":
        raise HTTPException(status_code=400, detail="Validated case outputs are not available")
    return state


def _preauth_entry(state: CaseState, insurer: str) -> dict:
    entry = next((item for item in state.preauth if item["insurer"].casefold() == insurer.casefold()), None)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"No pre-auth draft for {insurer}")
    return entry


class SubmitPreauthRequest(BaseModel):
    scenario: Literal["approved", "rejected", "clarification_required", "timeout", "error_500"] | None = None


@router.post("/{case_id}/preauthorizations/{insurer}", status_code=202)
def submit_case_preauth(case_id: str, insurer: str, request: SubmitPreauthRequest):
    with _CASE_WRITE_LOCK:
        state = _released_case(case_id).model_copy(deep=True)
        entry = _preauth_entry(state, insurer)
        if entry.get("request_id"):
            return entry
        if not any(required is True for required in entry["requirements_by_cpt"].values()):
            raise HTTPException(status_code=409, detail="No verified pre-authorization requirement")
        claim = next(item for item in state.claims if item["kind"] == "surgery")
        payload = PreauthRequest(
            insurer=entry["insurer"], member_id=entry["member_id"], policy_id=entry["policy_id"],
            coverage_designation=entry["coverage_designation"], patient={"name": claim["patient"]},
            diagnosis=[item if isinstance(item, dict) else {"text": item} for item in claim["diagnoses"]],
            procedures=[
                {"cpt": item["code"], "description": item["description"],
                 "estimated_amount_paise": item["amount_rupees"] * 100}
                for item in claim["line_items"] if item["code"] in claim["cpts"]
            ],
            estimated_total_paise=claim["billed_paise"], missing_fields=entry["missing_fields"],
        )
        client = _preauth_client(state, request.scenario)
        try:
            result = client.submit(payload)
        except InsurerError as exc:
            _CASES[case_id] = state
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        entry.update(result.model_dump(), status_source="mock_api")
        _CASES[case_id] = state
        return entry


@router.get("/{case_id}/preauthorizations/{insurer}")
def poll_case_preauth(case_id: str, insurer: str):
    with _CASE_WRITE_LOCK:
        state = _released_case(case_id).model_copy(deep=True)
        entry = _preauth_entry(state, insurer)
        request_id = entry.get("request_id")
        if not request_id:
            raise HTTPException(status_code=409, detail="No mock request has been submitted")
        try:
            result = _preauth_client(state).poll(entry["insurer"], request_id)
        except InsurerError as exc:
            _CASES[case_id] = state
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        if result.request_id != request_id:
            raise HTTPException(status_code=502, detail="Mock returned a different request identifier")
        entry.update(result.model_dump(), status_source="mock_api")
        _CASES[case_id] = state
        return entry


def _preauth_client(state: CaseState, scenario: str | None = None) -> InsurerClient:
    return InsurerClient(lambda details: state.audit.append(
        AuditEvent(node="preauthorization", event_type="tool_call", details=details)
    ), scenario)


@router.get("/{case_id}/letters/{insurer}")
def get_preauth_letter(case_id: str, insurer: str):
    state = _released_case(case_id)
    match = next((p for p in state.preauth if p["insurer"].lower() == insurer.lower()), None)
    if not match:
        raise HTTPException(status_code=404, detail=f"No pre-auth draft for {insurer}")
    claim = next((item for item in state.claims if item.get("claim_id") == "CLM-AARAV-ACL"), {})
    params = _preauth_document_parameters(state, claim, match)
    content = build_preauth_letter_text(
        insurer=match["insurer"], **params,
    )
    return {"insurer": match["insurer"], "status": "draft", "content": content}


def _preauth_document_parameters(state: CaseState, claim: Dict[str, Any], match: Dict[str, Any]) -> Dict[str, Any]:
    findings = claim.get("diagnoses")
    if findings and isinstance(findings[0], dict):
        findings = [item.get("text", "MISSING") for item in findings]
    line_items = [item for item in claim.get("line_items", []) if item["code"] in claim.get("cpts", [])]
    sources = {doc["document_type"]: doc["source_filename"] for doc in state.documents}
    mri_doc = next((doc for doc in state.documents if doc.get("document_type") == "mri_report"), None)
    mri_source = sources.get("mri_report", "Sen scenario MRI fixture")
    estimate_source = sources.get("surgeon_estimate", "Sen scenario surgeon estimate fixture")
    confirmed_icd10 = (
        state.document_reviews.get(mri_doc["source_filename"], {}).get("confirmed_icd10_codes")
        if mri_doc
        else None
    )
    candidate_icd10 = mri_doc.get("candidate_icd10_codes", []) if mri_doc else [
        {
            "code": {"value": "S83.51-"},
            "description": "Complete tear of ACL (laterality unspecified in MRI; e.g., S83.511A right / S83.512A left, initial encounter)",
        },
        {
            "code": {"value": "S83.2-"},
            "description": "Medial meniscus tear (laterality unspecified in MRI; e.g., S83.241A right / S83.242A left, initial encounter)",
        },
    ]
    primary_match = next((p for p in state.preauth if p.get("coverage_designation") == "primary"), None)
    primary_insurer_name = (
        f"{primary_match['insurer']} (Primary)" if primary_match else "Insurer2 (Plan B)"
    )
    return {
        "designation": match["coverage_designation"],
        "patient_name": claim.get("patient"),
        "estimated_total_paise": claim.get("billed_paise"),
        "missing_fields": match.get("missing_fields", []),
        "findings": findings,
        "line_items": line_items,
        "member_id": match["member_id"],
        "policy_id": match["policy_id"],
        "policyholder_name": match["policyholder_name"],
        "mri_source": mri_source,
        "estimate_source": estimate_source,
        "confirmed_icd10_codes": confirmed_icd10,
        "candidate_icd10_codes": candidate_icd10,
        "primary_insurer_name": primary_insurer_name,
    }


@router.get("/{case_id}/letters/{insurer}/pdf")
def download_preauth_letter_pdf(case_id: str, insurer: str):
    state = _released_case(case_id)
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


@router.get("/{case_id}/report/pdf")
def download_case_report(case_id: str):
    state = _released_case(case_id)
    summary = financial_summary(state)
    if summary is None:
        raise HTTPException(status_code=400, detail="No validated case report is available")
    return Response(
        content=build_case_report(state, summary),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="duco-case-{case_id}.pdf"'},
    )


@router.get("/{case_id}/audio")
def get_audio_briefing(case_id: str, request: Request, response: Response, voice: str | None = None):
    state = _released_case(case_id)
    if len(state.calculations) < 2:
        raise HTTPException(status_code=400, detail="Calculations not yet available")
    provider = getattr(request.app.state, "tts_provider", None)
    fallback_provider = getattr(request.app.state, "tts_fallback", None)
    fallback_reason = None
    if voice is not None:
        fallback_provider = None
        try:
            provider = selected_voice(request, voice)
        except SpeechUnavailable:
            provider = None
            fallback_reason = "The selected voice is unavailable. Choose another voice to generate audio."
    if isinstance(provider, AzureSpeechProvider) and not is_bundled_demo(state.documents):
        provider = None
        fallback_reason = "Azure Speech is restricted to the bundled synthetic case inputs."
    summary = financial_summary(state)
    result = build_audio_briefing_response(
        state.calculations[0], state.calculations[1], provider=provider, preauth=state.preauth,
        payer_orders={decision["patient"]: decision for decision in state.cob_decisions},
        household=summary["household"] if summary else None,
        fallback_provider=fallback_provider, fallback_reason=fallback_reason,
    )
    with _CASE_WRITE_LOCK:
        if _CASES.get(case_id) is not state:
            raise HTTPException(status_code=409, detail="Case changed while preparing the briefing. Generate it again.")
    response.headers["Cache-Control"] = "no-store"
    audio_data = result.pop("audio_data")
    if audio_data is not None:
        result["audio_data"] = base64.b64encode(audio_data).decode("ascii")
    else:
        result["audio_data"] = None
    return result
