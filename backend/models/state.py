"""Pydantic-typed shared agent state, provenance, checkpoints, and audit models."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ProvenanceClass(str, Enum):
    ASSIGNMENT_FACT = "assignment_fact"
    EXTRACTED = "extracted"
    INFERRED = "inferred"
    MOCK_CONFIG = "mock_config"
    MISSING = "missing"
    HUMAN_CONFIRMED = "human_confirmed"


class PlanStep(BaseModel):
    step: str
    status: str = "pending"
    reason: str = ""


class HumanCheckpoint(BaseModel):
    checkpoint_id: str
    type: str
    question: str
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    status: str = "open"
    resolution: Dict[str, Any] = Field(default_factory=dict)


class ValidationResult(BaseModel):
    validation_id: str
    check: str
    result: str  # pass | fail | warn
    details: str
    triggered_action: str = "none"


class AuditEvent(BaseModel):
    ts: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    node: str
    event_type: str
    details: str


class CaseState(BaseModel):
    case_id: str
    run_id: str
    status: str = "running"  # running | awaiting_human | blocked | completed | failed
    current_node: str = "intake"
    user_query: str = ""
    query_intents: List[str] = Field(default_factory=list)
    plan: List[PlanStep] = Field(default_factory=list)
    claims: List[Dict[str, Any]] = Field(default_factory=list)
    documents: List[Dict[str, Any]] = Field(default_factory=list)
    document_confirmations: Dict[str, List[str]] = Field(default_factory=dict)
    document_reviews: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    cob_decisions: List[Dict[str, Any]] = Field(default_factory=list)
    calculations: List[Dict[str, Any]] = Field(default_factory=list)
    assumption_scenarios: Optional[Dict[str, Any]] = None
    validations: List[ValidationResult] = Field(default_factory=list)
    preauth: List[Dict[str, Any]] = Field(default_factory=list)
    missing_info: List[Dict[str, Any]] = Field(default_factory=list)
    human_checkpoints: List[HumanCheckpoint] = Field(default_factory=list)
    retry_counters: Dict[str, int] = Field(default_factory=dict)
    audit: List[AuditEvent] = Field(default_factory=list)
