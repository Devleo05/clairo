"""Stateful conditional agent orchestrator with reflection, retries, and HITL."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
import uuid

from backend.models.state import AuditEvent, CaseState, HumanCheckpoint, PlanStep, ValidationResult
from backend.services.calculation import ClaimLine, calculate_line_claim, undetermined
from backend.services.claim_ledger import calculate_pt_assumption_scenarios
from backend.services.cob import evaluate_cob_rules
from backend.services.extraction import OCR_CONFIDENCE_THRESHOLD, validate_cpt_code
from backend.services.insurers import InsurerClient, InsurerError
from backend.services.llm_reasoner import (
    ReasoningProvider,
    configured_reasoner,
    explain_blocked_or_paused,
    reflect_on_preauth_drafts,
    resolve_intents,
)
from backend.services.money import paise_to_inr_str
from backend.services.intake import claims_from_documents, parse_query_intents

def _log(state: CaseState, node: str, event_type: str, details: str) -> None:
    state.audit.append(AuditEvent(node=node, event_type=event_type, details=details))


def _confirmed_total(resolution: Dict[str, Any]) -> Optional[int]:
    value = resolution.get("confirmed_total_rupees")
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def valid_document_resolution(state: CaseState, checkpoint: HumanCheckpoint, resolution: dict) -> bool:
    evidence = checkpoint.evidence[0] if checkpoint.evidence else {}
    key = evidence.get("key")
    if key in {"missing_document", "identity_mismatch", "code_description_mismatch", "line_amount_conflict"}:
        return False
    if key == "candidate_codes":
        codes = resolution.get("confirmed_codes")
        return isinstance(codes, list) and sorted(evidence["candidate_codes"]) == sorted(
            code for code in codes if isinstance(code, str)
        ) and all(isinstance(code, str) for code in codes)
    if key in {"amount_confirmation", "total_mismatch"}:
        total = _confirmed_total(resolution)
        if total is None:
            return False
        document = next((doc for doc in state.documents
                         if doc.get("source_filename") == evidence.get("source_filename")), {})
        if document.get("document_type") == "surgeon_estimate":
            amounts = [item["amount_rupees"]["value"] for item in document.get("line_items", [])]
            return bool(amounts) and all(amount is not None and amount > 0 for amount in amounts) and sum(amounts) == total
        return bool(document)
    if key == "missing_diagnosis":
        codes = resolution.get("confirmed_icd10_codes")
        has_confirmed_icd10 = (
            isinstance(codes, list)
            and bool(codes)
            and all(isinstance(code, str) and bool(code.strip()) for code in codes)
        )
        return resolution.get("acknowledge_missing") is True or resolution.get("confirmed") is True or has_confirmed_icd10
    if key == "missing_coverage":
        return resolution.get("acknowledge_missing") is True or resolution.get("confirmed") is True
    return resolution.get("confirmed") is True


def _resolved_for(state: CaseState, key: str, filename: Optional[str] = None) -> Optional[HumanCheckpoint]:
    for checkpoint in state.human_checkpoints:
        if checkpoint.status != "resolved":
            continue
        evidence = checkpoint.evidence[0] if checkpoint.evidence else {}
        if evidence.get("key") != key or (filename is not None and evidence.get("source_filename") != filename):
            continue
        if valid_document_resolution(state, checkpoint, checkpoint.resolution):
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
        if checkpoint.status != "resolved" or not checkpoint.evidence or not valid_document_resolution(state, checkpoint, checkpoint.resolution):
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
            icd10_codes = resolution.get("confirmed_icd10_codes")
            if isinstance(icd10_codes, list) and all(isinstance(c, str) and c.strip() for c in icd10_codes) and icd10_codes:
                state.document_reviews[filename]["confirmed_icd10_codes"] = sorted({c.strip() for c in icd10_codes})
                if isinstance(resolution.get("laterality_note"), str) and resolution["laterality_note"].strip():
                    state.document_reviews[filename]["laterality_note"] = resolution["laterality_note"].strip()
        elif key in {"total_mismatch", "amount_confirmation"}:
            confirmed_total = _confirmed_total(resolution)
            if confirmed_total is not None:
                state.document_reviews.setdefault(filename, {})["human_confirmed_total_rupees"] = confirmed_total
        elif key in {"missing_diagnosis", "missing_coverage"}:
            if resolution.get("acknowledge_missing") is True or resolution.get("confirmed") is True:
                state.document_reviews.setdefault(filename, {})[key + "_acknowledged"] = True
            if key == "missing_diagnosis":
                icd10_codes = resolution.get("confirmed_icd10_codes")
                if isinstance(icd10_codes, list) and all(isinstance(c, str) and c.strip() for c in icd10_codes) and icd10_codes:
                    state.document_reviews.setdefault(filename, {})["confirmed_icd10_codes"] = sorted({c.strip() for c in icd10_codes})
                    if isinstance(resolution.get("laterality_note"), str) and resolution["laterality_note"].strip():
                        state.document_reviews[filename]["laterality_note"] = resolution["laterality_note"].strip()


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
        if document.get("document_type") == "user_query":
            continue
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
        line_conflicts = [conflict for conflict in amount_conflicts if conflict["label"] == "estimated charge"]
        if line_conflicts:
            _add_checkpoint(state, "EXTRACTION_VERIFY", "line_amount_conflict",
                            "Replace the estimate with one whose line charges can be verified.",
                            filename, {"ocr_amount_conflicts": line_conflicts})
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

        patient = document.get("patient_name", {}).get("value")
        expected_patient = "Priya Sen" if document["document_type"] == "pt_invoice" else "Aarav Sen"
        if not patient or patient.casefold() != expected_patient.casefold():
            _add_checkpoint(state, "EXTRACTION_VERIFY", "identity_mismatch",
                            "Replace the document with one showing the expected patient.",
                            filename, {"expected_patient": expected_patient})

        if document.get("document_type") == "surgeon_estimate":
            for item in document.get("line_items", []):
                code = item["cpt_code"]["value"]
                description = item["description"]["value"]
                if not validate_cpt_code(code, description)["valid"]:
                    _add_checkpoint(state, "EXTRACTION_VERIFY", "code_description_mismatch",
                                    "Replace the estimate with a verifiable code and description.",
                                    filename, {"code": code, "description": description})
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
        candidate_icd10 = [
            (candidate.get("code") or {}).get("value")
            for candidate in invoice.get("candidate_icd10_codes", [])
            if (candidate.get("code") or {}).get("value")
        ]
        _add_checkpoint(
            state, "DIAGNOSIS_MISSING", "missing_diagnosis",
            "Priya's PT invoice does not supply a diagnosis or ICD-10 code. Acknowledge the missing data or provide verified information.",
            filename,
            {"missing_fields": ["diagnosis", "icd10"], "candidate_icd10_codes": candidate_icd10},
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
                cpt = (claim.get("cpts") or ["97110"])[0]
                claim["line_items"] = [
                    {
                        "code": cpt,
                        "description": claim.get("service_description") or "Physical Therapy",
                        "amount_rupees": int(confirmed_total),
                    }
                ]
        if document.get("document_type") == "pt_invoice":
            confirmed_icd10 = state.document_reviews.get(filename, {}).get("confirmed_icd10_codes")
            if confirmed_icd10:
                claim["diagnoses"] = [
                    {"text": f"Human-confirmed ICD-10 {code}", "icd10": code, "provenance": "human_confirmed"}
                    for code in confirmed_icd10
                ]


def run_case_workflow(
    state: CaseState,
    simulate_low_confidence: bool = False,
    simulate_total_mismatch: bool = False,
    insurer_scenario: str | None = None,
    assumption_mode: bool = False,
    deductible_model: Literal["per_member", "family_shared"] = "family_shared",
    reasoner: ReasoningProvider | None = None,
) -> CaseState:
    """Execute the conditional multi-agent graph until completion or HITL checkpoint."""
    if state.current_node == "done" or state.status == "awaiting_human":
        return state

    active_reasoner = reasoner if reasoner is not None else configured_reasoner()
    clinical_documents = [doc for doc in state.documents if doc.get("document_type") != "user_query"]
    transcript = next((doc["transcript"] for doc in state.documents if doc.get("document_type") == "user_query"), None)
    if not state.plan:
        query_text = transcript if transcript is not None else state.user_query
        state.query_intents = resolve_intents(
            query_text,
            active_reasoner,
            parse_query_intents,
            lambda node, event_type, details: _log(state, node, event_type, details),
        )
        state.plan = [
            PlanStep(step="intake", status="pending"),
            PlanStep(step="extraction_validation", status="pending"),
            PlanStep(step="cob_decision", status="pending"),
            PlanStep(step="calculation", status="pending"),
            PlanStep(step="preauth_drafts", status="pending" if transcript is None or "preauth" in state.query_intents else "skipped"),
        ]

    # 1. Intake & Extraction
    if state.current_node == "intake":
        _log(state, "intake", "state_transition", f"Intake identified request intents: {state.query_intents or 'none'}")
        if not state.claims:
            if clinical_documents:
                state.claims = claims_from_documents(clinical_documents)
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
                    "line_items": [
                        {"code": "29888", "description": "Arthroscopically aided ACL reconstruction", "amount_rupees": 350000},
                        {"code": "29881", "description": "Knee arthroscopy, with meniscectomy", "amount_rupees": 100000},
                    ],
                    "diagnoses": [
                        {"text": "Complete tear of the anterior cruciate ligament (ACL)", "icd10": None, "provenance": "assignment_fact"},
                        {"text": "Medial meniscus tear", "icd10": None, "provenance": "assignment_fact"},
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
                    "line_items": [
                        {"code": "97110", "description": "Physical Therapy Evaluation and Therapeutic Exercise", "amount_rupees": 30000},
                    ],
                    "diagnoses": [{"text": "Chronic back pain", "icd10": None, "provenance": "missing"}],
                    "candidate_icd10_codes": [
                        {"code": "M54.50", "description": "Low back pain, unspecified (unconfirmed candidate)", "confirmation_status": "candidate"},
                        {"code": "G89.29", "description": "Other chronic pain (unconfirmed candidate)", "confirmation_status": "candidate"},
                    ],
                },
                ]
        state.plan[0].status = "done"
        state.current_node = "extraction_validation"

    # 2. Extraction Validation (bounded retry + HITL)
    if state.current_node == "extraction_validation":
        if clinical_documents:
            for doc in clinical_documents:
                filename = doc.get("source_filename")
                if doc.get("extraction_status") != "needs_review" or state.document_reviews.get(filename, {}).get("human_verified"):
                    continue
                confidences = [
                    field.get("confidence")
                    for field in (doc.get("patient_name"), doc.get("stated_total_rupees"))
                    if isinstance(field, dict) and isinstance(field.get("confidence"), (int, float))
                ]
                if confidences and min(confidences) < OCR_CONFIDENCE_THRESHOLD:
                    attempts = min(state.retry_counters.get("extraction", 0) + 1, 3)
                    state.retry_counters["extraction"] = attempts
                    _log(
                        state,
                        "extraction_validation",
                        "retry",
                        f"Real low OCR confidence ({min(confidences):.1f}) on {filename}; bounded retry/review count={attempts}",
                    )
                    state.validations.append(
                        ValidationResult(
                            validation_id=str(uuid.uuid4()),
                            check="extraction",
                            result="warn",
                            details=f"Low OCR confidence on {filename}; gated for human verification",
                            triggered_action="retry",
                        )
                    )
            _document_validation_checkpoints(state)
            _sync_document_claims(state)
            if any(checkpoint.status == "open" for checkpoint in state.human_checkpoints):
                state.status = "awaiting_human"
                explain_blocked_or_paused(
                    "awaiting_human",
                    "Document review checkpoints require human confirmation",
                    [cp.question for cp in state.human_checkpoints if cp.status == "open"],
                    active_reasoner,
                    lambda node, event_type, details: _log(state, node, event_type, details),
                )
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

    if state.current_node != "cob_decision":
        return state

    # Keep calculations and drafts private until every case-level gate succeeds.
    state.status = "running"
    state.cob_decisions = []
    state.calculations = []
    state.assumption_scenarios = None
    state.preauth = []
    client = InsurerClient(lambda details: _log(state, "insurer_lookup", "tool_call", details), insurer_scenario)
    lookups = []
    try:
        for claim in state.claims:
            policies = client.lookup(claim["patient"], claim["cpts"])
            decision = evaluate_cob_rules(claim["patient"], *policies.values())
            lookups.append((claim, policies, decision))
    except InsurerError as exc:
        return _block_release(state, "insurer_lookup", str(exc), active_reasoner)

    _reflect(state, "insurer_lookup", "pass", "Verified policy, membership, eligibility, coverage, benefits and rules")
    state.cob_decisions = [decision for _, _, decision in lookups]
    if any(decision["status"] != "determined" for _, _, decision in lookups):
        return _block_release(
            state,
            "cob_decision",
            "Conflicting or incomplete COB rules require review of insurer configuration",
            active_reasoner,
        )
    state.plan[2].status = "done"
    _reflect(state, "cob_decision", "pass", "Resolved one primary and one secondary payer per claim")

    calculations = []
    drafts = []
    for claim, policies, decision in lookups:
        primary = policies[decision["primary"]["insurer"]]
        secondary = policies[decision["secondary"]["insurer"]]
        calculation = _calculate_verified_claim(claim, primary, secondary)
        calculations.append(calculation)
        if not calculation["invariants_passed"]:
            return _block_release(state, "calculation", "Payment reconciliation failed")
        if claim["kind"] != "surgery" or calculation["status"] != "estimated":
            continue
        if state.plan[4].status == "skipped":
            continue
        for role, policy in (("primary", primary), ("secondary", secondary)):
            requirements = policy["preauth_requirements"]
            unknown = [cpt for cpt, required in requirements.items() if required is None]
            missing = ["icd10", "surgeon", "hospital"]
            missing.extend(f"preauth_requirement:{cpt}" for cpt in unknown)
            insurer = policy["insurer"]
            drafts.append({
                "insurer": insurer, "coverage_designation": role, "status": "draft",
                "status_source": "none", "missing_fields": missing,
                "member_id": policy["member_id"], "policy_id": policy["policy_id"],
                "policyholder_name": policy["primary_policyholder"].get("name") or "MISSING",
                "requirements_by_cpt": requirements, "policy_config_version": policy["config_version"],
                "letter_summary": (
                    f"Pre-auth draft for {insurer} ({policy['plan']}, {role}) - "
                    f"Aarav Sen ACL reconstruction, est. {paise_to_inr_str(claim['billed_paise'])}. "
                    f"Missing: {', '.join(missing)}."
                ),
            })

    state.plan[3].status = "done"
    _reflect(state, "math", "pass", "Reconciled payable estimates and retained explicit unknown outcomes")
    state.calculations = calculations
    if assumption_mode:
        by_kind = {claim["kind"]: (claim, policies, calc) for (claim, policies, _), calc in zip(lookups, calculations)}
        if "surgery" in by_kind and "physical_therapy" in by_kind:
            aarav_claim, aarav_policies, aarav_calc = by_kind["surgery"]
            priya_claim, _, _ = by_kind["physical_therapy"]
            policy_list = list(aarav_policies.values())
            if len(policy_list) == 2:
                state.assumption_scenarios = calculate_pt_assumption_scenarios(
                    aarav_claim,
                    aarav_calc,
                    priya_claim,
                    policy_list[0],
                    policy_list[1],
                    deductible_model=deductible_model,
                )
                if state.assumption_scenarios is not None:
                    _log(
                        state,
                        "calculation",
                        "decision",
                        f"Computed illustrative PT assumption scenarios (deductible_model={deductible_model}); strict default liability remains undetermined",
                    )
    if drafts and active_reasoner is not None:
        surgery_claim = next((item for item in state.claims if item.get("kind") == "surgery"), {})
        drafts = reflect_on_preauth_drafts(
            drafts,
            surgery_claim,
            active_reasoner,
            lambda node, event_type, details: _log(state, node, event_type, details),
            lambda check, result, details, action: _reflect(state, check, result, details, action),
        )
    state.preauth = drafts
    if state.plan[4].status != "skipped":
        state.plan[4].status = "done"
    _reflect(state, "output_release", "pass", "Released validated estimates and grounded draft metadata")
    state.current_node = "done"
    state.status = "completed"
    return state


def _reflect(state: CaseState, check: str, result: str, details: str, action: str = "none") -> None:
    state.validations.append(ValidationResult(
        validation_id=str(uuid.uuid4()), check=check, result=result,
        details=details, triggered_action=action,
    ))
    _log(state, check, "validation", details)


def _block_release(
    state: CaseState,
    check: str,
    details: str,
    reasoner: ReasoningProvider | None = None,
) -> CaseState:
    state.status = "blocked"
    state.current_node = "cob_decision"
    state.plan[2].status = "pending"
    state.calculations = []
    state.assumption_scenarios = None
    state.preauth = []
    _reflect(state, check, "fail", details, "review_insurer_data_and_retry")
    explain_blocked_or_paused(
        "blocked",
        details,
        [],
        reasoner,
        lambda node, event_type, details_msg: _log(state, node, event_type, details_msg),
    )
    return state


def _calculate_verified_claim(claim: dict, primary: dict, secondary: dict) -> dict:
    missing = list(claim.get("missing_fields", []))
    billed = claim.get("billed_paise")
    cpts = claim["cpts"]
    if billed is None:
        missing.append("estimate_total" if claim["kind"] == "surgery" else "invoice_total")
    if not cpts and claim["kind"] == "surgery":
        missing.append("human_confirmed_cpt_codes")
    if claim["kind"] == "surgery" and not claim.get("diagnoses"):
        missing.append("clinical_findings")
    if claim["kind"] == "physical_therapy":
        if not cpts and "pt_treatment_coverage" not in missing:
            missing.append("pt_treatment_coverage")

    if missing:
        return undetermined(claim["claim_id"], billed, missing)
    items = claim.get("line_items", [])
    if (set(cpts) != {item["code"] for item in items}
            or any(type(item.get("amount_rupees")) is not int for item in items)):
        return undetermined(claim["claim_id"], billed, ["verified_claim_lines"], valid=False)
    return calculate_line_claim(
        claim["claim_id"], billed,
        [ClaimLine(str(index), item["code"], item["amount_rupees"] * 100) for index, item in enumerate(items)],
        primary, secondary,
    )
