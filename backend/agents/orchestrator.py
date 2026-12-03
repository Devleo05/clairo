"""Stateful conditional agent orchestrator with reflection, retries, and HITL."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import uuid

from backend.models.state import AuditEvent, CaseState, HumanCheckpoint, PlanStep, ValidationResult
from backend.services.calculation import calculate_claim
from backend.services.cob import evaluate_cob_rules

ROOT = Path(__file__).resolve().parents[2]
POLICIES_DIR = ROOT / "mock_data" / "policies"


def _load_policies() -> tuple[dict[str, Any], dict[str, Any]]:
    pol_a = json.loads((POLICIES_DIR / "insurer1_plan_a.json").read_text())
    pol_b = json.loads((POLICIES_DIR / "insurer2_plan_b.json").read_text())
    return pol_a, pol_b


def _log(state: CaseState, node: str, event_type: str, details: str) -> None:
    state.audit.append(AuditEvent(node=node, event_type=event_type, details=details))


def run_case_workflow(
    state: CaseState,
    simulate_low_confidence: bool = False,
    simulate_total_mismatch: bool = False,
) -> CaseState:
    """Execute the conditional multi-agent graph until completion or HITL checkpoint."""
    if not state.plan:
        state.plan = [
            PlanStep(step="intake", status="pending"),
            PlanStep(step="extraction_validation", status="pending"),
            PlanStep(step="cob_decision", status="pending"),
            PlanStep(step="calculation", status="pending"),
            PlanStep(step="preauth_drafts", status="pending"),
        ]

    # 1. Intake & Extraction
    if state.current_node == "intake":
        _log(state, "intake", "state_transition", "Parsed user query and initialized Sen dual-coverage claims")
        if not state.claims:
            state.claims = [
                {
                    "claim_id": "CLM-AARAV-ACL",
                    "patient": "Aarav Sen",
                    "kind": "surgery",
                    "billed_paise": 45000000,
                    "stated_total_paise": 45000000 if not simulate_total_mismatch else 40000000,
                    "computed_total_paise": 45000000,
                    "cpts": ["29888", "29881"],
                    "diagnoses": [{"text": "Complete ACL tear; medial meniscus tear", "icd10": None, "provenance": "extracted"}],
                },
                {
                    "claim_id": "CLM-PRIYA-PT",
                    "patient": "Priya Sen",
                    "kind": "physical_therapy",
                    "billed_paise": 3000000,
                    "stated_total_paise": 3000000,
                    "computed_total_paise": 3000000,
                    "cpts": ["97110"],
                    "diagnoses": [{"text": "Chronic back pain", "icd10": None, "provenance": "missing"}],
                },
            ]
        state.plan[0].status = "done"
        state.current_node = "extraction_validation"

    # 2. Extraction Validation (bounded retry + HITL)
    if state.current_node == "extraction_validation":
        if simulate_low_confidence:
            attempts = state.retry_counters.get("extraction", 0) + 1
            state.retry_counters["extraction"] = attempts
            _log(state, "extraction_validation", "retry", f"Low OCR confidence, retry attempt {attempts}")
            if attempts < 3:
                state.validations.append(
                    ValidationResult(
                        validation_id=str(uuid.uuid4()),
                        check="extraction",
                        result="warn",
                        details="Low confidence; retrying with alternate preprocessing",
                        triggered_action="retry",
                    )
                )
                return state
            else:
                cp = HumanCheckpoint(
                    checkpoint_id=str(uuid.uuid4()),
                    type="EXTRACTION_VERIFY",
                    question="OCR confidence remained low after 3 attempts. Please confirm billed amount.",
                )
                state.human_checkpoints.append(cp)
                state.status = "awaiting_human"
                _log(state, "extraction_validation", "human_action", "Raised EXTRACTION_VERIFY checkpoint")
                return state

        for clm in state.claims:
            if clm["stated_total_paise"] != clm["computed_total_paise"]:
                cp = HumanCheckpoint(
                    checkpoint_id=str(uuid.uuid4()),
                    type="EXTRACTION_VERIFY",
                    question=f"Line-item sum ({clm['computed_total_paise']}) != stated total ({clm['stated_total_paise']}) for {clm['claim_id']}.",
                )
                state.human_checkpoints.append(cp)
                state.status = "awaiting_human"
                _log(state, "extraction_validation", "validation", "Total mismatch detected; awaiting human")
                return state

        state.validations.append(
            ValidationResult(validation_id=str(uuid.uuid4()), check="extraction", result="pass", details="Totals consistent")
        )
        state.plan[1].status = "done"
        state.current_node = "cob_decision"

    # 3. COB Decision
    pol_a, pol_b = _load_policies()
    if state.current_node == "cob_decision":
        state.cob_decisions = [
            evaluate_cob_rules("Aarav Sen", pol_a, pol_b),
            evaluate_cob_rules("Priya Sen", pol_a, pol_b),
        ]
        _log(state, "cob_decision", "decision", "Evaluated COB rules for Aarav Sen and Priya Sen")
        state.plan[2].status = "done"
        state.current_node = "calculation"

    # 4. Deterministic Calculation + Validation
    if state.current_node == "calculation":
        aarav_calc = calculate_claim(
            claim_id="CLM-AARAV-ACL",
            billed_paise=45000000,
            primary_policy=pol_b,
            secondary_policy=pol_a,
            required_cpts=["29888", "29881"],
        )
        priya_calc = calculate_claim(
            claim_id="CLM-PRIYA-PT",
            billed_paise=3000000,
            primary_policy=pol_a,
            secondary_policy=pol_b,
            required_cpts=["97110"],
        )
        state.calculations = [aarav_calc, priya_calc]
        if not aarav_calc.get("invariants_passed", False):
            state.status = "blocked"
            _log(state, "calculation", "validation", "Calculation invariant failed; blocked")
            return state
        state.validations.append(
            ValidationResult(validation_id=str(uuid.uuid4()), check="math", result="pass", details="All invariants passed")
        )
        state.plan[3].status = "done"
        state.current_node = "preauth_drafts"

    # 5. Pre-Auth Letter Drafts (never claims approval)
    if state.current_node == "preauth_drafts":
        state.preauth = [
            {
                "insurer": "Insurer2",
                "coverage_designation": "primary",
                "status": "draft",
                "status_source": "none",
                "missing_fields": ["icd10", "surgeon", "hospital"],
                "letter_summary": "Pre-auth draft for Insurer2 (Plan B, Primary) - Aarav Sen ACL reconstruction (CPT 29888, 29881), est. ₹4,50,000. Missing: ICD-10, surgeon, hospital.",
            },
            {
                "insurer": "Insurer1",
                "coverage_designation": "secondary",
                "status": "draft",
                "status_source": "none",
                "missing_fields": ["icd10", "surgeon", "hospital"],
                "letter_summary": "Pre-auth draft for Insurer1 (Plan A, Secondary) - Aarav Sen ACL reconstruction (CPT 29888, 29881), est. ₹4,50,000. Missing: ICD-10, surgeon, hospital.",
            },
        ]
        state.plan[4].status = "done"
        state.status = "completed"
        state.current_node = "done"
        _log(state, "preauth_drafts", "decision", "Generated two insurer-specific pre-auth drafts with missing fields flagged")

    return state
