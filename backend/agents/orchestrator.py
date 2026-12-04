"""Stateful conditional agent orchestrator with reflection, retries, and HITL."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
import uuid

from backend.models.state import AuditEvent, CaseState, HumanCheckpoint, PlanStep, ValidationResult
from backend.services.calculation import calculate_claim
from backend.services.cob import evaluate_cob_rules
from backend.services.intake import claims_from_documents
from backend.services.mock_insurer_client import MockInsurerClient, MockInsurerError


def _log(state: CaseState, node: str, event_type: str, details: str) -> None:
    state.audit.append(AuditEvent(node=node, event_type=event_type, details=details))


def _log_mock_calls(state: CaseState, client: MockInsurerClient) -> None:
    for method, operation, status_code in client.calls:
        _log(state, "mock_insurer_api", "tool_call", "{} {} returned HTTP {}".format(method, operation, status_code))


def _pause_for_insurer_api(state: CaseState, error: MockInsurerError, stage: str) -> CaseState:
    _log(state, "mock_insurer_api", "error", "{} returned HTTP {}; workflow paused for review".format(
        error.operation, error.status_code
    ))
    existing = next((
        checkpoint for checkpoint in state.human_checkpoints
        if checkpoint.status == "open"
        and checkpoint.evidence
        and checkpoint.evidence[0].get("key") == "insurer_api_unavailable"
        and checkpoint.evidence[0].get("stage") == stage
    ), None)
    if existing is None:
        state.human_checkpoints.append(HumanCheckpoint(
            checkpoint_id=str(uuid.uuid4()),
            type="INSURER_API_REVIEW",
            question="The fictional insurer API could not complete {} (HTTP {}). Review the mock service and confirm when it is ready to retry.".format(
                stage.replace("_", " "), error.status_code
            ),
            evidence=[{
                "key": "insurer_api_unavailable",
                "stage": stage,
                "operation": error.operation,
                "status_code": error.status_code,
                "retryable": error.status_code in {500, 502, 503, 504},
            }],
        ))
    state.status = "awaiting_human"
    return state


def _confirmed_total(resolution: Dict[str, Any]) -> Optional[int]:
    value = resolution.get("confirmed_total_rupees")
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _resolved_for(state: CaseState, key: str, filename: Optional[str] = None) -> Optional[HumanCheckpoint]:
    for checkpoint in state.human_checkpoints:
        if checkpoint.status != "resolved":
            continue
        evidence = checkpoint.evidence[0] if checkpoint.evidence else {}
        if evidence.get("key") != key or (filename is not None and evidence.get("source_filename") != filename):
            continue
        resolution = checkpoint.resolution
        if key == "candidate_codes":
            expected = set(evidence.get("candidate_codes", []))
            accepted = set(resolution.get("confirmed_codes", []))
            if expected and expected.issubset(accepted):
                return checkpoint
        elif key == "document_extraction" and resolution.get("confirmed") is True:
            return checkpoint
        elif key in {"total_mismatch", "amount_confirmation"} and _confirmed_total(resolution) is not None:
            return checkpoint
        elif key in {"missing_diagnosis", "missing_coverage"} and (
            resolution.get("acknowledge_missing") is True or resolution.get("confirmed") is True
        ):
            return checkpoint
        elif key not in {"candidate_codes", "document_extraction", "total_mismatch", "amount_confirmation", "missing_diagnosis", "missing_coverage"}:
            return checkpoint
    return None


def _add_checkpoint(
    state: CaseState, checkpoint_type: str, key: str, question: str,
    source_filename: Optional[str] = None, evidence: Optional[Dict[str, Any]] = None,
) -> None:
    if _resolved_for(state, key, source_filename):
        return
    for checkpoint in state.human_checkpoints:
        first = checkpoint.evidence[0] if checkpoint.evidence else {}
        if checkpoint.status == "open" and first.get("key") == key and first.get("source_filename") == source_filename:
            return
    state.human_checkpoints.append(HumanCheckpoint(
        checkpoint_id=str(uuid.uuid4()),
        type=checkpoint_type,
        question=question,
        evidence=[{"key": key, "source_filename": source_filename, **(evidence or {})}],
    ))
    _log(state, "document_validation", "human_action", "Raised {} checkpoint ({}) for {}".format(
        checkpoint_type, key, source_filename or "missing document"
    ))


def _apply_document_reviews(state: CaseState) -> None:
    """Apply only explicit human acknowledgements; keep original evidence intact."""
    for checkpoint in state.human_checkpoints:
        if checkpoint.status != "resolved" or not checkpoint.evidence:
            continue
        evidence = checkpoint.evidence[0]
        key = evidence.get("key")
        filename = evidence.get("source_filename")
        if not filename:
            continue
        resolution = checkpoint.resolution
        if key == "candidate_codes":
            record = next((doc for doc in state.documents if doc.get("source_filename") == filename), {})
            allowed = {
                item.get("cpt_code", {}).get("value") for item in record.get("line_items", [])
            }
            accepted = set(resolution.get("confirmed_codes", [])) & allowed
            state.document_confirmations[filename] = sorted(accepted)
        elif key == "document_extraction" and resolution.get("confirmed") is True:
            state.document_reviews.setdefault(filename, {})["human_verified"] = True
        elif key in {"total_mismatch", "amount_confirmation"}:
            confirmed_total = _confirmed_total(resolution)
            if confirmed_total is not None:
                state.document_reviews.setdefault(filename, {})["human_confirmed_total_rupees"] = confirmed_total
        elif key in {"missing_diagnosis", "missing_coverage"}:
            if resolution.get("acknowledge_missing") is True or resolution.get("confirmed") is True:
                state.document_reviews.setdefault(filename, {})[key + "_acknowledged"] = True


def _document_validation_checkpoints(state: CaseState) -> None:
    """Require review for extraction uncertainty, mismatches, and unconfirmed codes."""
    _apply_document_reviews(state)
    known_types = {document.get("document_type") for document in state.documents}
    for required in ("mri_report", "surgeon_estimate", "pt_invoice"):
        if required not in known_types:
            _add_checkpoint(
                state, "EXTRACTION_VERIFY", "missing_document",
                "Upload the required {} document before using document-driven claims.".format(required),
                evidence={"document_type": required},
            )

    for document in state.documents:
        filename = document.get("source_filename")
        review = state.document_reviews.get(filename, {})
        amount_conflicts = document.get("ocr_amount_conflicts", [])
        mismatch_validation = next((validation for validation in document.get("validation", [])
                                    if validation.get("check") == "line_items_match_stated_total"
                                    and not validation.get("passed")), None)
        if (document.get("extraction_status") != "extracted" or document.get("review_required")) and not review.get("human_verified"):
            _add_checkpoint(
                state, "EXTRACTION_VERIFY", "document_extraction",
                "Verify extracted fields for {}; extraction status is {}.".format(
                    filename, document.get("extraction_status")
                ),
                filename,
                {"status": document.get("extraction_status"), "reasons": document.get("review_reasons", [])},
            )
        if mismatch_validation and not review.get("human_confirmed_total_rupees"):
            _add_checkpoint(
                state, "EXTRACTION_VERIFY", "total_mismatch",
                "Estimate line items do not match the OCR-read total. Inspect {} and enter the correct stated total in rupees.".format(filename),
                filename, {"validation": mismatch_validation, "ocr_amount_conflicts": amount_conflicts},
            )
        elif amount_conflicts and not review.get("human_confirmed_total_rupees"):
            candidates = sorted({
                candidate.get("value_rupees")
                for conflict in amount_conflicts
                for candidate in conflict.get("candidates", [])
                if isinstance(candidate.get("value_rupees"), int)
            })
            _add_checkpoint(
                state, "EXTRACTION_VERIFY", "amount_confirmation",
                "OCR readings disagree on the amount for {}. Inspect the original document and enter the confirmed total in rupees. OCR candidates: {}.".format(
                    filename, ", ".join(str(value) for value in candidates) or "unavailable"
                ),
                filename, {"ocr_amount_conflicts": amount_conflicts, "candidate_totals_rupees": candidates},
            )

        if document.get("document_type") == "surgeon_estimate":
            if not document.get("line_items") or document.get("stated_total_rupees", {}).get("value") is None:
                _add_checkpoint(
                    state, "EXTRACTION_VERIFY", "document_extraction",
                    "The estimate is missing required line items or a stated total; verify the document fields.",
                    filename, {"missing_fields": ["line_items", "stated_total"]},
                )
            candidate_codes = [
                item.get("cpt_code", {}).get("value") for item in document.get("line_items", [])
                if item.get("cpt_code", {}).get("value")
            ]
            confirmed_codes = set(state.document_confirmations.get(filename, []))
            if set(candidate_codes) - confirmed_codes:
                _add_checkpoint(
                    state, "EXTRACTION_VERIFY", "candidate_codes",
                    "Confirm the CPT codes read from the estimate before they are used for claim calculations.",
                    filename, {"candidate_codes": candidate_codes},
                )

        if document.get("document_type") == "mri_report" and not document.get("findings"):
            _add_checkpoint(
                state, "EXTRACTION_VERIFY", "document_extraction",
                "No clinical findings were extracted from the MRI report; verify the document fields.",
                filename, {"missing_fields": ["findings"]},
            )
        if document.get("document_type") == "pt_invoice" and (
            document.get("stated_total_rupees", {}).get("value") is None
            or document.get("service_description", {}).get("value") is None
        ):
            _add_checkpoint(
                state, "EXTRACTION_VERIFY", "document_extraction",
                "The PT invoice is missing a required total or service description; verify the document fields.",
                filename, {"missing_fields": ["stated_total", "service_description"]},
            )

    invoice = next((doc for doc in state.documents if doc.get("document_type") == "pt_invoice"), None)
    if invoice:
        filename = invoice.get("source_filename")
        review = state.document_reviews.get(filename, {})
        _add_checkpoint(
            state, "DIAGNOSIS_MISSING", "missing_diagnosis",
            "Priya's PT invoice does not supply a diagnosis or ICD-10 code. Acknowledge the missing data or provide verified information.",
            filename, {"missing_fields": ["diagnosis", "icd10"]},
        )
        _add_checkpoint(
            state, "POLICY_DATA_MISSING", "missing_coverage",
            "Priya's PT treatment coverage is not configured. Acknowledge that her patient responsibility remains undetermined.",
            filename, {"missing_fields": ["pt_treatment_coverage"]},
        )


def _sync_document_claims(state: CaseState) -> None:
    claims_by_id = {claim.get("claim_id"): claim for claim in state.claims}
    claim_for_document = {
        "surgeon_estimate": "CLM-AARAV-ACL",
        "pt_invoice": "CLM-PRIYA-PT",
    }
    for document in state.documents:
        filename = document.get("source_filename")
        claim = claims_by_id.get(claim_for_document.get(document.get("document_type")))
        if not claim:
            continue
        if document.get("document_type") == "surgeon_estimate":
            claim["cpts"] = list(state.document_confirmations.get(filename, []))
        confirmed_total = state.document_reviews.get(filename, {}).get("human_confirmed_total_rupees")
        if confirmed_total is not None:
            amount_paise = int(confirmed_total) * 100
            claim["billed_paise"] = amount_paise
            claim["stated_total_paise"] = amount_paise
            if document.get("document_type") == "pt_invoice":
                claim["computed_total_paise"] = amount_paise


def run_case_workflow(
    state: CaseState,
    simulate_low_confidence: bool = False,
    simulate_total_mismatch: bool = False,
    mock_insurer_scenario: Optional[str] = None,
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

    if any(
        checkpoint.status == "open"
        and checkpoint.evidence
        and checkpoint.evidence[0].get("key") == "insurer_api_unavailable"
        for checkpoint in state.human_checkpoints
    ):
        state.status = "awaiting_human"
        return state

    # 1. Intake & Extraction
    if state.current_node == "intake":
        _log(
            state,
            "intake",
            "state_transition",
            "Received case request; claim facts will come from validated documents or the configured fictional demo scenario",
        )
        if not state.claims:
            if state.documents:
                state.claims = claims_from_documents(state.documents)
                _log(state, "intake", "decision", "Created claims only from uploaded structured document records")
            else:
                state.claims = [
                {
                    "claim_id": "CLM-AARAV-ACL",
                    "patient": "Aarav Sen",
                    "kind": "surgery",
                    "billed_paise": 45000000,
                    "stated_total_paise": 45000000 if not simulate_total_mismatch else 40000000,
                    "computed_total_paise": 45000000,
                    "cpts": ["29888", "29881"],
                    "diagnoses": [
                        {"text": "Complete tear of the anterior cruciate ligament (ACL)", "icd10": None, "provenance": "extracted"},
                        {"text": "Medial meniscus tear", "icd10": None, "provenance": "extracted"},
                    ],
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
        if state.documents:
            _document_validation_checkpoints(state)
            _sync_document_claims(state)
            if any(checkpoint.status == "open" for checkpoint in state.human_checkpoints):
                state.status = "awaiting_human"
                return state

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
                estimate = next((doc for doc in state.documents if doc.get("document_type") == "surgeon_estimate"), None)
                if estimate and state.document_reviews.get(estimate.get("source_filename"), {}).get("human_confirmed_total_rupees") is not None:
                    continue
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
            ValidationResult(
                validation_id=str(uuid.uuid4()), check="extraction", result="pass",
                details="Totals consistent or explicitly resolved through human review",
            )
        )
        state.plan[1].status = "done"
        state.current_node = "cob_decision"

    # 3. Fetch policy data and evaluate COB from the mock insurer API responses.
    pol_a = pol_b = None
    if state.current_node in {"cob_decision", "calculation"}:
        client = MockInsurerClient(mock_insurer_scenario)
        required_codes = {
            claim.get("patient"): claim.get("cpts", [])
            for claim in state.claims
        }
        try:
            policies, eligibility = client.load_policy_bundle(required_codes)
        except MockInsurerError as error:
            _log_mock_calls(state, client)
            client.close()
            return _pause_for_insurer_api(state, error, "policy_verification")
        _log_mock_calls(state, client)
        client.close()
        pol_a, pol_b = policies["Insurer1"], policies["Insurer2"]
        state.mock_insurer_eligibility = eligibility
        for claim in state.claims:
            for item in eligibility:
                if item.get("patient") == claim.get("patient"):
                    if item.get("active") is False or item.get("service_covered") is False:
                        state.validations.append(ValidationResult(
                            validation_id=str(uuid.uuid4()), check="mock_insurer_eligibility", result="fail",
                            details="Mock eligibility rejected a configured service for {} under {}.".format(
                                claim.get("patient"), item.get("insurer")
                            ), triggered_action="blocked",
                        ))
                        state.status = "blocked"
                        _log(state, "mock_insurer_api", "validation", "Eligibility was inactive or service was not covered; calculation stopped")
                        return state

    if state.current_node == "cob_decision":
        patients = [claim.get("patient") for claim in state.claims]
        aarav_name = next((name for name in patients if name and name.startswith("Aarav")), "Aarav Sen")
        priya_name = next((name for name in patients if name and name.startswith("Priya")), "Priya Sen")
        state.cob_decisions = [
            evaluate_cob_rules(aarav_name, pol_a, pol_b),
            evaluate_cob_rules(priya_name, pol_a, pol_b),
        ]
        _log(state, "cob_decision", "decision", "Evaluated COB rules for Aarav Sen and Priya Sen")
        state.plan[2].status = "done"
        state.current_node = "calculation"

    # 4. Deterministic Calculation + Validation
    if state.current_node == "calculation":
        aarav_claim = next((claim for claim in state.claims if claim.get("claim_id") == "CLM-AARAV-ACL"), {})
        priya_claim = next((claim for claim in state.claims if claim.get("claim_id") == "CLM-PRIYA-PT"), {})
        if state.documents:
            aarav_amount = aarav_claim.get("billed_paise")
            aarav_cpts = aarav_claim.get("cpts", [])
            if aarav_amount is None or not aarav_cpts or not aarav_claim.get("diagnoses"):
                missing = []
                if aarav_amount is None:
                    missing.append("estimate_total")
                if not aarav_cpts:
                    missing.append("human_confirmed_cpt_codes")
                if not aarav_claim.get("diagnoses"):
                    missing.append("clinical_findings")
                aarav_calc = {
                    "claim_id": "CLM-AARAV-ACL", "currency": "INR", "money_unit": "paise",
                    "billed_paise": aarav_amount, "status": "cannot_determine",
                    "missing_fields": missing, "invariants_passed": True,
                }
            else:
                aarav_calc = calculate_claim(
                    claim_id="CLM-AARAV-ACL", billed_paise=aarav_amount,
                    primary_policy=pol_b, secondary_policy=pol_a, required_cpts=aarav_cpts,
                )
            priya_missing = list(priya_claim.get("missing_fields", []))
            priya_amount = priya_claim.get("billed_paise")
            if priya_missing or priya_amount is None:
                if priya_amount is None:
                    priya_missing.append("invoice_total")
                priya_calc = {
                    "claim_id": "CLM-PRIYA-PT", "currency": "INR", "money_unit": "paise",
                    "billed_paise": priya_amount, "status": "cannot_determine",
                    "missing_fields": priya_missing, "invariants_passed": True,
                }
            else:
                priya_calc = calculate_claim(
                    claim_id="CLM-PRIYA-PT", billed_paise=priya_amount,
                    primary_policy=pol_a, secondary_policy=pol_b,
                    required_cpts=priya_claim.get("cpts", []),
                )
        else:
            aarav_calc = calculate_claim(
                claim_id="CLM-AARAV-ACL", billed_paise=45000000,
                primary_policy=pol_b, secondary_policy=pol_a, required_cpts=["29888", "29881"],
            )
            priya_calc = calculate_claim(
                claim_id="CLM-PRIYA-PT", billed_paise=3000000,
                primary_policy=pol_a, secondary_policy=pol_b, required_cpts=["97110"],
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
        aarav_billed = next((claim.get("billed_paise") for claim in state.claims if claim.get("claim_id") == "CLM-AARAV-ACL"), 45000000)
        aarav_claim = next((claim for claim in state.claims if claim.get("claim_id") == "CLM-AARAV-ACL"), {})
        missing_amount = aarav_billed is None
        total_label = "MISSING" if missing_amount else "₹{:,.0f}".format(aarav_billed / 100)
        aarav_missing_fields = ["icd10", "member_id", "surgeon", "hospital"]
        if missing_amount:
            aarav_missing_fields.append("estimated_total")
        if not state.preauth:
            state.preauth = [
                {
                    "insurer": "Insurer2",
                    "coverage_designation": "primary",
                    "status": "draft",
                    "status_source": "none",
                    "missing_fields": aarav_missing_fields,
                    "letter_summary": "Pre-auth draft for Insurer2 (Plan B, Primary) - Aarav Sen ACL reconstruction, est. {}. Missing: ICD-10, member ID, surgeon, hospital.".format(total_label),
                },
                {
                    "insurer": "Insurer1",
                    "coverage_designation": "secondary",
                    "status": "draft",
                    "status_source": "none",
                    "missing_fields": aarav_missing_fields,
                    "letter_summary": "Pre-auth draft for Insurer1 (Plan A, Secondary) - Aarav Sen ACL reconstruction, est. {}. Missing: ICD-10, member ID, surgeon, hospital.".format(total_label),
                },
            ]

        for draft in state.preauth:
            prior_submission = draft.get("mock_submission", {})
            if prior_submission and prior_submission.get("status") != "unavailable":
                continue
            if missing_amount or not aarav_claim.get("cpts"):
                draft["mock_submission"] = {
                    "status": "not_submitted",
                    "status_source": "workflow_validation",
                    "reason": "A confirmed estimate total and procedure codes are required for mock submission.",
                }
                continue
            line_items = aarav_claim.get("line_items") or []
            procedures = [
                {
                    "cpt": item.get("code") or item.get("cpt_code"),
                    "description": item.get("description"),
                    "estimated_amount_paise": (
                        int(item["amount_rupees"]) * 100 if item.get("amount_rupees") is not None else None
                    ),
                }
                for item in line_items
            ] or [{"cpt": code} for code in aarav_claim.get("cpts", [])]
            mock_client = MockInsurerClient(mock_insurer_scenario)
            try:
                response = mock_client.submit_preauth(
                    draft["insurer"],
                    "Aarav Sen",
                    {
                        "coverage_designation": draft["coverage_designation"],
                        "patient": {"name": "Aarav Sen"},
                        "diagnosis": aarav_claim.get("diagnoses", []),
                        "procedures": procedures,
                        "estimated_total_paise": aarav_billed,
                        "clinical_evidence": aarav_claim.get("source_documents", []),
                        "missing_fields": draft["missing_fields"],
                    },
                )
            except MockInsurerError as error:
                _log_mock_calls(state, mock_client)
                mock_client.close()
                draft["mock_submission"] = {
                    "status": "unavailable",
                    "status_source": "none",
                    "http_status": error.status_code,
                }
                return _pause_for_insurer_api(state, error, "preauth_submission")
            _log_mock_calls(state, mock_client)
            mock_client.close()
            draft["mock_submission"] = {
                **response,
                "status_source": "mock_insurer_api",
            }
            _log(state, "mock_insurer_api", "preauth_status", "{} mock pre-authorization status: {}".format(
                draft["insurer"], response["status"]
            ))
        state.plan[4].status = "done"
        state.status = "completed"
        state.current_node = "done"
        _log(state, "preauth_drafts", "decision", "Generated two insurer-specific pre-auth drafts with missing fields flagged")

    return state
