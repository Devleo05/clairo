"""Opt-in, strictly bounded LLM reasoning and reflection adapter.

Disabled by default (`DUCO_LLM_PROVIDER=off`). Never computes or modifies financial amounts.
All calls are schema-validated, timeout-bounded, and fall back safely to deterministic logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from typing import Any, Callable, List, Protocol

import httpx
from pydantic import BaseModel, Field, ValidationError


ALLOWED_INTENTS = ("surgery", "physical_therapy", "payer_order", "patient_cost", "preauth")
MAX_REFLECTION_ITERATIONS = 2
_DEFAULT_TIMEOUT_SECONDS = 8.0


class ReasoningUnavailable(RuntimeError):
    """Raised when an opt-in LLM provider is unavailable or returns invalid output."""


class IntentExtractionResult(BaseModel):
    intents: List[str] = Field(default_factory=list)


class LetterCritiqueResult(BaseModel):
    passed: bool
    issues: List[str] = Field(default_factory=list)
    suggested_note: str = ""


class BlockedExplanationResult(BaseModel):
    explanation: str


class ReasoningProvider(Protocol):
    """Contract for optional LLM-backed intent extraction, letter critique, and explanations."""

    name: str

    def extract_intents(self, query: str) -> List[str]: ...

    def critique_preauth_draft(self, draft_context: dict[str, Any]) -> LetterCritiqueResult: ...

    def explain_pause_or_block(self, status: str, reason: str, open_checkpoints: List[str]) -> str: ...


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = [line for line in text.splitlines() if not line.strip().startswith("```")]
        text = "\n".join(lines).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("No JSON object found in model output")
    parsed = json.loads(text[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("Expected JSON object")
    return parsed


@dataclass(frozen=True)
class HttpLLMReasoner:
    """Opt-in Gemini or OpenAI REST adapter using httpx with strict timeouts and JSON schemas."""

    provider: str
    api_key: str = field(repr=False)
    model: str
    timeout_seconds: float = _DEFAULT_TIMEOUT_SECONDS

    @property
    def name(self) -> str:
        return f"{self.provider}:{self.model}"

    def _complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if not self.api_key:
            raise ReasoningUnavailable("LLM API key is not configured")
        try:
            with httpx.Client(
                timeout=self.timeout_seconds,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                if self.provider == "gemini":
                    url = (
                        f"https://generativelanguage.googleapis.com/v1beta/models/"
                        f"{self.model}:generateContent"
                    )
                    response = client.post(
                        url,
                        headers={"x-goog-api-key": self.api_key, "Content-Type": "application/json"},
                        json={
                            "systemInstruction": {"parts": [{"text": system_prompt}]},
                            "contents": [{"parts": [{"text": user_prompt}]}],
                            "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
                        },
                    )
                    response.raise_for_status()
                    body = response.json()
                    text = body["candidates"][0]["content"]["parts"][0]["text"]
                    return _extract_json_object(text)

                if self.provider == "openai":
                    response = client.post(
                        "https://api.openai.com/v1/chat/completions",
                        headers={
                            "Authorization": f"Bearer {self.api_key}",
                            "Content-Type": "application/json",
                        },
                        json={
                            "model": self.model,
                            "temperature": 0,
                            "response_format": {"type": "json_object"},
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                        },
                    )
                    response.raise_for_status()
                    body = response.json()
                    text = body["choices"][0]["message"]["content"]
                    return _extract_json_object(text)
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise ReasoningUnavailable("LLM provider request failed or returned unusable JSON") from exc

        raise ReasoningUnavailable(f"Unsupported LLM provider: {self.provider}")

    def extract_intents(self, query: str) -> List[str]:
        payload = self._complete_json(
            "Classify the patient's insurance request into a subset of allowed intents. "
            f"Allowed values: {list(ALLOWED_INTENTS)}. Return JSON: {{\"intents\": [...]}}.",
            query,
        )
        parsed = IntentExtractionResult.model_validate(payload)
        return [intent for intent in ALLOWED_INTENTS if intent in set(parsed.intents)]

    def critique_preauth_draft(self, draft_context: dict[str, Any]) -> LetterCritiqueResult:
        payload = self._complete_json(
            "Audit a pre-authorization draft metadata payload for completeness: patient identity, "
            "payer role, MRI evidence, CPT codes, missing-field warnings, and secondary EOB prerequisite "
            "when coverage_designation is secondary. Never invent clinical or financial values. "
            "Return JSON: {\"passed\": bool, \"issues\": [str], \"suggested_note\": str}.",
            json.dumps(draft_context, sort_keys=True),
        )
        return LetterCritiqueResult.model_validate(payload)

    def explain_pause_or_block(self, status: str, reason: str, open_checkpoints: List[str]) -> str:
        payload = self._complete_json(
            "Write a 1-2 sentence plain-language explanation of why the insurance workflow paused or "
            "blocked and what concrete user action unblocks it. Do not invent numbers. "
            "Return JSON: {\"explanation\": str}.",
            json.dumps({"status": status, "reason": reason, "open_checkpoints": open_checkpoints}),
        )
        return BlockedExplanationResult.model_validate(payload).explanation.strip()


def configured_reasoner() -> ReasoningProvider | None:
    """Return an opt-in LLM reasoner only when DUCO_LLM_PROVIDER is explicitly enabled."""
    provider = os.environ.get("DUCO_LLM_PROVIDER", "off").strip().lower()
    if provider in {"", "off", "none", "false", "0"}:
        return None
    if provider == "gemini":
        key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not key:
            return None
        model = os.environ.get("DUCO_LLM_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
        return HttpLLMReasoner(provider="gemini", api_key=key, model=model)
    if provider == "openai":
        key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not key:
            return None
        model = os.environ.get("DUCO_LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
        return HttpLLMReasoner(provider="openai", api_key=key, model=model)
    return None


def resolve_intents(
    query: str,
    reasoner: ReasoningProvider | None,
    fallback_fn: Callable[[str], List[str]],
    audit_fn: Callable[[str, str, str], None],
) -> List[str]:
    """Use optional LLM intent extraction with strict vocabulary validation and regex fallback."""
    if reasoner is None or not query.strip():
        return fallback_fn(query)
    try:
        raw = reasoner.extract_intents(query)
        if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
            raise ValueError("Intents must be a list of strings")
        validated = [intent for intent in ALLOWED_INTENTS if intent in set(raw)]
        if not validated:
            raise ValueError("No valid intents returned by LLM")
        audit_fn("intake", "llm_reasoning", f"LLM intent extraction ({reasoner.name}) identified: {validated}")
        return validated
    except (ReasoningUnavailable, ValidationError, ValueError, TypeError, RuntimeError):
        fallback = fallback_fn(query)
        audit_fn("intake", "llm_fallback", f"LLM intent extraction fell back to deterministic parser: {fallback}")
        return fallback


def reflect_on_preauth_drafts(
    drafts: List[dict[str, Any]],
    claim: dict[str, Any],
    reasoner: ReasoningProvider | None,
    audit_fn: Callable[[str, str, str], None],
    validation_fn: Callable[[str, str, str, str], None],
) -> List[dict[str, Any]]:
    """Run a bounded (max 2 iterations) non-financial critique & revision loop on pre-auth drafts."""
    if reasoner is None or not drafts:
        return drafts

    findings = [
        item.get("text", "") if isinstance(item, dict) else str(item)
        for item in claim.get("diagnoses", [])
    ]
    reflected: List[dict[str, Any]] = []
    for draft in drafts:
        current = dict(draft)
        for iteration in range(1, MAX_REFLECTION_ITERATIONS + 1):
            context = {
                "insurer": current.get("insurer"),
                "coverage_designation": current.get("coverage_designation"),
                "patient": claim.get("patient"),
                "findings": findings,
                "cpts": sorted((current.get("requirements_by_cpt") or {}).keys()),
                "missing_fields": current.get("missing_fields", []),
                "secondary_requires_primary_eob": current.get("coverage_designation") == "secondary",
                "letter_summary": current.get("letter_summary", ""),
            }
            try:
                critique = reasoner.critique_preauth_draft(context)
                if not isinstance(critique, LetterCritiqueResult):
                    critique = LetterCritiqueResult.model_validate(critique)
            except (ReasoningUnavailable, ValidationError, ValueError, TypeError, RuntimeError):
                audit_fn(
                    "preauth_drafts",
                    "llm_fallback",
                    f"Pre-auth reflection fell back to deterministic checks for {current.get('insurer')}",
                )
                break

            if critique.passed:
                validation_fn(
                    "preauth_reflection",
                    "pass",
                    f"{current.get('insurer')} draft passed reflection on iteration {iteration}",
                    "none",
                )
                break

            issues_text = "; ".join(critique.issues) or "additional draft clarity requested"
            note = critique.suggested_note.strip()
            if not note and current.get("coverage_designation") == "secondary":
                note = "Attach primary insurer EOB prior to secondary adjudication."
            if note and note not in current.get("letter_summary", ""):
                current["letter_summary"] = f"{current.get('letter_summary', '').rstrip()} {note}".strip()
            current.setdefault("reflection_notes", []).append(issues_text)
            action = "revise_draft" if iteration < MAX_REFLECTION_ITERATIONS else "bound_reached"
            validation_fn(
                "preauth_reflection",
                "warn",
                f"{current.get('insurer')} reflection iteration {iteration}: {issues_text}",
                action,
            )
            audit_fn(
                "preauth_drafts",
                "llm_reflection",
                f"Applied bounded reflection iteration {iteration} for {current.get('insurer')}",
            )
        reflected.append(current)
    return reflected


def explain_blocked_or_paused(
    status: str,
    reason: str,
    open_checkpoints: List[str],
    reasoner: ReasoningProvider | None,
    audit_fn: Callable[[str, str, str], None],
) -> str | None:
    """Generate a concise plain-language explanation when paused/blocked; returns None on fallback."""
    if reasoner is None:
        return None
    try:
        explanation = reasoner.explain_pause_or_block(status, reason, open_checkpoints)
        if not isinstance(explanation, str) or not explanation.strip():
            raise ValueError("Empty explanation")
        cleaned = explanation.strip()
        audit_fn("workflow_guidance", "llm_reasoning", cleaned)
        return cleaned
    except (ReasoningUnavailable, ValidationError, ValueError, TypeError, RuntimeError):
        audit_fn("workflow_guidance", "llm_fallback", "Pause/block explanation fell back to deterministic status")
        return None
