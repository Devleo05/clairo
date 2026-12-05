"""Offline tests for optional LLM reasoning, reflection loop, fallbacks, and math isolation."""

from __future__ import annotations

import os
import uuid
from unittest.mock import patch

from backend.agents.orchestrator import run_case_workflow
from backend.models.state import CaseState
from backend.services.llm_reasoner import (
    HttpLLMReasoner,
    LetterCritiqueResult,
    ReasoningUnavailable,
    configured_reasoner,
    reflect_on_preauth_drafts,
    resolve_intents,
)


def test_configured_reasoner_is_off_by_default_and_never_leaks_api_keys():
    with patch.dict(os.environ, {}, clear=True):
        assert configured_reasoner() is None

    with patch.dict(os.environ, {"DUCO_LLM_PROVIDER": "off", "GEMINI_API_KEY": "secret-key"}, clear=True):
        assert configured_reasoner() is None

    with patch.dict(os.environ, {"DUCO_LLM_PROVIDER": "gemini"}, clear=True):
        assert configured_reasoner() is None

    with patch.dict(os.environ, {"DUCO_LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "top-secret-123"}, clear=True):
        reasoner = configured_reasoner()
        assert isinstance(reasoner, HttpLLMReasoner)
        assert "top-secret-123" not in repr(reasoner)
        assert "top-secret-123" not in reasoner.name


def test_llm_intent_extraction_and_deterministic_fallback_on_error_or_malformed_output():
    audit_events = []

    def audit(node: str, event_type: str, details: str) -> None:
        audit_events.append((node, event_type, details))

    class GoodReasoner:
        name = "mock:good"

        def extract_intents(self, query: str) -> list[str]:
            return ["preauth", "surgery", "ignored_unknown_intent"]

        def critique_preauth_draft(self, draft_context: dict) -> LetterCritiqueResult:
            return LetterCritiqueResult(passed=True)

        def explain_pause_or_block(self, status: str, reason: str, open_checkpoints: list[str]) -> str:
            return "Review open items."

    intents = resolve_intents("Help with my upcoming knee procedure paperwork", GoodReasoner(), lambda _: ["surgery"], audit)
    assert intents == ["surgery", "preauth"]
    assert audit_events[-1][1] == "llm_reasoning"

    class FailingReasoner(GoodReasoner):
        name = "mock:timeout"

        def extract_intents(self, query: str) -> list[str]:
            raise ReasoningUnavailable("simulated timeout")

    fallback_intents = resolve_intents("Which plan pays first?", FailingReasoner(), lambda _: ["payer_order"], audit)
    assert fallback_intents == ["payer_order"]
    assert audit_events[-1][1] == "llm_fallback"

    class MalformedReasoner(GoodReasoner):
        name = "mock:malformed"

        def extract_intents(self, query: str) -> list[str]:
            return ["not_in_vocab"]

    fallback_malformed = resolve_intents("PT bill", MalformedReasoner(), lambda _: ["physical_therapy"], audit)
    assert fallback_malformed == ["physical_therapy"]
    assert audit_events[-1][1] == "llm_fallback"


def test_bounded_preauth_reflection_pass_revise_and_cap_at_two_iterations():
    claim = {
        "patient": "Aarav Sen",
        "diagnoses": [{"text": "Complete ACL tear"}, {"text": "Medial meniscus tear"}],
    }
    drafts = [
        {
            "insurer": "Insurer2",
            "coverage_designation": "primary",
            "missing_fields": ["icd10", "surgeon", "hospital"],
            "requirements_by_cpt": {"29888": True, "29881": True},
            "letter_summary": "Primary draft summary.",
        },
        {
            "insurer": "Insurer1",
            "coverage_designation": "secondary",
            "missing_fields": ["icd10", "surgeon", "hospital"],
            "requirements_by_cpt": {"29888": True, "29881": True},
            "letter_summary": "Secondary draft summary.",
        },
    ]

    # Case 1: pass on first iteration.
    calls = []
    validations = []

    class PassFirstReasoner:
        name = "mock:pass"

        def extract_intents(self, query: str) -> list[str]:
            return ["surgery"]

        def critique_preauth_draft(self, draft_context: dict) -> LetterCritiqueResult:
            calls.append(draft_context["insurer"])
            return LetterCritiqueResult(passed=True)

        def explain_pause_or_block(self, status: str, reason: str, open_checkpoints: list[str]) -> str:
            return "Paused."

    out_pass = reflect_on_preauth_drafts(
        drafts,
        claim,
        PassFirstReasoner(),
        lambda n, e, d: None,
        lambda c, r, d, a: validations.append((c, r, a)),
    )
    assert calls == ["Insurer2", "Insurer1"]
    assert len(out_pass) == 2
    assert all(result == "pass" for _, result, _ in validations)

    # Case 2: critique on iteration 1, revise, pass on iteration 2 for primary;
    # always fail for secondary and stop strictly at MAX_REFLECTION_ITERATIONS (2).
    per_insurer_calls = {"Insurer2": 0, "Insurer1": 0}
    revise_validations = []

    class ReviseAndCapReasoner(PassFirstReasoner):
        name = "mock:revise"

        def critique_preauth_draft(self, draft_context: dict) -> LetterCritiqueResult:
            insurer = draft_context["insurer"]
            per_insurer_calls[insurer] += 1
            if insurer == "Insurer2" and per_insurer_calls[insurer] == 2:
                return LetterCritiqueResult(passed=True)
            return LetterCritiqueResult(
                passed=False,
                issues=["Include secondary EOB note"] if insurer == "Insurer1" else ["Clarify MRI link"],
                suggested_note="Attach primary EOB." if insurer == "Insurer1" else "MRI findings attached.",
            )

    out_revised = reflect_on_preauth_drafts(
        drafts,
        claim,
        ReviseAndCapReasoner(),
        lambda n, e, d: None,
        lambda c, r, d, a: revise_validations.append((c, r, d, a)),
    )
    assert per_insurer_calls == {"Insurer2": 2, "Insurer1": 2}
    assert "MRI findings attached." in out_revised[0]["letter_summary"]
    assert "Attach primary EOB." in out_revised[1]["letter_summary"]
    assert any(action == "bound_reached" for _, _, _, action in revise_validations)


def test_llm_reasoner_never_alters_financial_calculations_and_explains_blocked_cases():
    class MockReasoner:
        name = "mock:workflow"

        def extract_intents(self, query: str) -> list[str]:
            return ["surgery", "physical_therapy", "payer_order", "patient_cost", "preauth"]

        def critique_preauth_draft(self, draft_context: dict) -> LetterCritiqueResult:
            return LetterCritiqueResult(passed=True)

        def explain_pause_or_block(self, status: str, reason: str, open_checkpoints: list[str]) -> str:
            return "Insurer lookup timed out; retry the lookup to continue."

    baseline = run_case_workflow(CaseState(case_id=str(uuid.uuid4()), run_id=str(uuid.uuid4()), user_query="Need surgery and PT help"))
    with_llm = run_case_workflow(
        CaseState(case_id=str(uuid.uuid4()), run_id=str(uuid.uuid4()), user_query="Need surgery and PT help"),
        reasoner=MockReasoner(),
    )
    assert with_llm.status == "completed"
    # Deterministic integer-paise financial math must be 100% identical.
    assert with_llm.calculations == baseline.calculations
    assert any(v.check == "preauth_reflection" and v.result == "pass" for v in with_llm.validations)

    blocked = run_case_workflow(
        CaseState(case_id=str(uuid.uuid4()), run_id=str(uuid.uuid4())),
        insurer_scenario="timeout",
        reasoner=MockReasoner(),
    )
    assert blocked.status == "blocked"
    assert any(
        ev.node == "workflow_guidance" and "retry the lookup" in ev.details
        for ev in blocked.audit
    )


def test_real_low_confidence_ocr_document_tracks_bounded_retry_before_hitl():
    state = CaseState(
        case_id=str(uuid.uuid4()),
        run_id=str(uuid.uuid4()),
        documents=[{
            "source_filename": "priya_pt_invoice.png",
            "document_type": "pt_invoice",
            "extraction_status": "needs_review",
            "review_required": True,
            "patient_name": {"value": "Priya Sen", "confidence": 42.0},
            "stated_total_rupees": {"value": 30000, "confidence": 42.0},
            "service_description": {"value": "Physical Therapy Evaluation and Therapeutic Exercise"},
            "candidate_codes": [],
        }],
    )
    paused = run_case_workflow(state)
    assert paused.status == "awaiting_human"
    assert paused.retry_counters.get("extraction", 0) == 1
    assert any(ev.event_type == "retry" and "Real low OCR confidence" in ev.details for ev in paused.audit)
