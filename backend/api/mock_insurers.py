"""Mock Insurance API endpoints for Insurer1 (Plan A) and Insurer2 (Plan B)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Optional
import uuid

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[2]
POLICIES_DIR = ROOT / "mock_data" / "policies"

router = APIRouter(tags=["mock-insurers"])

_PREAUTH_STORE: dict[str, dict[str, Any]] = {}
_CLAIMS_STORE: dict[str, dict[str, Any]] = {}


def _load_insurer_policy(insurer: str) -> dict[str, Any]:
    key = insurer.lower()
    if key == "insurer1":
        path = POLICIES_DIR / "insurer1_plan_a.json"
    elif key == "insurer2":
        path = POLICIES_DIR / "insurer2_plan_b.json"
    else:
        raise HTTPException(status_code=404, detail={"code": "INSURER_NOT_FOUND", "message": f"Unknown insurer: {insurer}"})
    return json.loads(path.read_text())


def _find_member(policy: dict[str, Any], member_id: str) -> dict[str, Any]:
    holder = policy["primary_policyholder"]
    if holder["member_id"] == member_id:
        return {"member_id": member_id, "name": holder["name"], "role": "policyholder", "policy_id": policy["policy_id"]}
    for dep in policy.get("dependents", []):
        if dep["member_id"] == member_id:
            return {"member_id": member_id, "name": dep["name"], "role": "dependent", "policy_id": policy["policy_id"]}
    raise HTTPException(status_code=404, detail={"code": "MEMBER_NOT_FOUND", "message": f"Member {member_id} not found"})


def _check_scenario(scenario: Optional[str], *, preauthorization: bool = False) -> None:
    if scenario == "timeout" or (preauthorization and scenario == "preauth_timeout"):
        raise HTTPException(status_code=504, detail={"code": "TIMEOUT_SIMULATED", "message": "Simulated upstream timeout", "retryable": True})
    if scenario == "error_500":
        raise HTTPException(status_code=500, detail={"code": "INTERNAL_ERROR", "message": "Simulated 500 error", "retryable": True})


class PreauthRequest(BaseModel):
    insurer: str
    member_id: str
    policy_id: str
    coverage_designation: str
    patient: dict[str, Any]
    diagnosis: list[dict[str, Any]]
    procedures: list[dict[str, Any]]
    estimated_total_paise: int
    clinical_evidence: list[dict[str, Any]] = []
    missing_fields: list[str] = []


class ClaimRequest(BaseModel):
    insurer: str
    member_id: str
    policy_id: str
    billed_paise: int
    line_items: list[dict[str, Any]] = []


@router.get("/{insurer}/insurance/policies/{policy_id}")
def get_policy(insurer: str, policy_id: str, x_mock_scenario: Optional[str] = Header(default=None)):
    _check_scenario(x_mock_scenario)
    pol = _load_insurer_policy(insurer)
    if pol["policy_id"] != policy_id:
        raise HTTPException(status_code=404, detail={"code": "POLICY_NOT_FOUND", "message": f"Policy {policy_id} not found"})
    if x_mock_scenario == "lapsed":
        pol = {**pol, "status": "lapsed"}
    return pol


@router.get("/{insurer}/insurance/members/{member_id}")
def get_member(insurer: str, member_id: str, x_mock_scenario: Optional[str] = Header(default=None)):
    _check_scenario(x_mock_scenario)
    pol = _load_insurer_policy(insurer)
    return _find_member(pol, member_id)


@router.get("/{insurer}/insurance/coverage/{member_id}")
def get_coverage(insurer: str, member_id: str, x_mock_scenario: Optional[str] = Header(default=None)):
    _check_scenario(x_mock_scenario)
    pol = _load_insurer_policy(insurer)
    _find_member(pol, member_id)
    return {
        "member_id": member_id,
        "policy_id": pol["policy_id"],
        "treatment_coverage": pol["treatment_coverage"],
        "exclusions": pol["exclusions"],
        "_disclaimer": "FICTIONAL",
    }


@router.get("/{insurer}/insurance/eligibility/{member_id}")
def get_eligibility(
    insurer: str,
    member_id: str,
    cpt: Optional[str] = Query(default=None),
    x_mock_scenario: Optional[str] = Header(default=None),
):
    _check_scenario(x_mock_scenario)
    pol = _load_insurer_policy(insurer)
    member = _find_member(pol, member_id)
    active = pol["status"] == "active" and x_mock_scenario != "lapsed"
    cov = pol["treatment_coverage"].get(cpt, {}) if cpt else {}
    return {
        "member_id": member_id,
        "active": active,
        "role": member["role"],
        "service_covered": cov.get("covered") if cpt else None,
        "preauth_required": cov.get("preauth_required") if cpt else None,
        "exclusion_reason": None,
        "waiting_period_satisfied": None,
    }


@router.get("/{insurer}/insurance/benefits/{member_id}")
def get_benefits(insurer: str, member_id: str, x_mock_scenario: Optional[str] = Header(default=None)):
    _check_scenario(x_mock_scenario)
    pol = _load_insurer_policy(insurer)
    _find_member(pol, member_id)
    return {
        "member_id": member_id,
        "policy_id": pol["policy_id"],
        "currency": pol["currency"],
        "money_unit": pol["money_unit"],
        "deductible_paise": pol["deductible_paise"],
        "remaining_deductible_paise": pol["remaining_deductible_paise"],
        "coinsurance": pol["coinsurance"],
        "copay_paise": pol["copay_paise"],
        "annual_limit_paise": pol["annual_limit_paise"],
        "remaining_limit_paise": pol["remaining_limit_paise"],
        "calculation_order": pol["calculation_order"],
        "config_version": pol["config_version"],
        "_disclaimer": "FICTIONAL",
    }


@router.get("/{insurer}/insurance/cob-rules/{member_id}")
def get_cob_rules(insurer: str, member_id: str, x_mock_scenario: Optional[str] = Header(default=None)):
    _check_scenario(x_mock_scenario)
    pol = _load_insurer_policy(insurer)
    _find_member(pol, member_id)
    return {
        "member_id": member_id,
        **pol["cob_rules"],
        "_disclaimer": "FICTIONAL mock configuration for development and testing",
    }


@router.post("/{insurer}/insurance/preauthorization", status_code=202)
def submit_preauth(insurer: str, req: PreauthRequest, x_mock_scenario: Optional[str] = Header(default=None)):
    _check_scenario(x_mock_scenario, preauthorization=True)
    pol = _load_insurer_policy(insurer)
    _find_member(pol, req.member_id)
    req_id = f"PA-MOCK-{uuid.uuid4().hex[:8].upper()}"
    status = "pending"
    if x_mock_scenario == "rejected":
        status = "rejected"
    elif x_mock_scenario == "clarification_required":
        status = "clarification_required"
    elif x_mock_scenario == "approved":
        status = "approved"
    record = {
        "request_id": req_id,
        "insurer": pol["insurer"],
        "status": status,
        "approved_amount_paise": req.estimated_total_paise if status == "approved" else None,
        "reason": "Simulated scenario" if status != "pending" else None,
        "clarification_requested": ["surgeon_details"] if status == "clarification_required" else [],
        "received_at": datetime.now(timezone.utc).isoformat(),
    }
    _PREAUTH_STORE[req_id] = record
    return {"request_id": req_id, "status": status, "received_at": record["received_at"]}


@router.get("/{insurer}/insurance/preauthorization/{request_id}")
def get_preauth_status(insurer: str, request_id: str):
    _load_insurer_policy(insurer)
    if request_id not in _PREAUTH_STORE:
        raise HTTPException(status_code=404, detail={"code": "PREAUTH_NOT_FOUND", "message": f"Request {request_id} not found"})
    return _PREAUTH_STORE[request_id]


@router.post("/{insurer}/insurance/claims", status_code=202)
def submit_claim(insurer: str, req: ClaimRequest, x_mock_scenario: Optional[str] = Header(default=None)):
    _check_scenario(x_mock_scenario)
    pol = _load_insurer_policy(insurer)
    _find_member(pol, req.member_id)
    claim_id = f"CLM-MOCK-{uuid.uuid4().hex[:8].upper()}"
    record = {
        "claim_id": claim_id,
        "insurer": pol["insurer"],
        "status": "pending",
        "approved_amount_paise": None,
        "payment_paise": None,
        "eob_ref": None,
    }
    _CLAIMS_STORE[claim_id] = record
    return {"claim_id": claim_id, "status": "pending"}


@router.get("/{insurer}/insurance/claims/{claim_id}")
def get_claim_status(insurer: str, claim_id: str):
    _load_insurer_policy(insurer)
    if claim_id not in _CLAIMS_STORE:
        raise HTTPException(status_code=404, detail={"code": "CLAIM_NOT_FOUND", "message": f"Claim {claim_id} not found"})
    return _CLAIMS_STORE[claim_id]
