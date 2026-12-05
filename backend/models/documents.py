"""Typed, evidence-carrying records produced from uploaded documents."""

from __future__ import annotations

from enum import Enum
from typing import Generic, List, Optional, TypeVar

from pydantic import BaseModel, Field


T = TypeVar("T")


class EvidenceSource(str, Enum):
    EXTRACTED = "extracted"
    INFERRED = "inferred"
    MISSING = "missing"


class EvidenceField(BaseModel, Generic[T]):
    """A value and the exact document evidence that supports it."""

    value: Optional[T] = None
    source_type: EvidenceSource
    source_filename: Optional[str] = None
    page_number: Optional[int] = None
    confidence: Optional[float] = None
    evidence_text: Optional[str] = None


class StructuredLineItem(BaseModel):
    cpt_code: EvidenceField[str]
    description: EvidenceField[str]
    amount_rupees: EvidenceField[int]


class CodeCandidate(BaseModel):
    code_system: str
    code: EvidenceField[str]
    confirmation_status: str = "candidate"
    description: Optional[str] = None


class DocumentValidation(BaseModel):
    check: str
    passed: bool
    details: str


class StructuredDocument(BaseModel):
    source_filename: str
    document_type: str
    extraction_status: str
    ocr_amount_conflicts: List[dict] = Field(default_factory=list)
    patient_name: EvidenceField[str]
    diagnoses: List[EvidenceField[str]] = Field(default_factory=list)
    findings: List[EvidenceField[str]] = Field(default_factory=list)
    service_description: EvidenceField[str]
    service_dates: List[EvidenceField[str]] = Field(default_factory=list)
    invoice_notes: List[EvidenceField[str]] = Field(default_factory=list)
    line_items: List[StructuredLineItem] = Field(default_factory=list)
    stated_total_rupees: EvidenceField[int]
    candidate_codes: List[CodeCandidate] = Field(default_factory=list)
    candidate_icd10_codes: List[CodeCandidate] = Field(default_factory=list)
    icd10_code: EvidenceField[str]
    validation: List[DocumentValidation] = Field(default_factory=list)
    review_required: bool = False
    review_reasons: List[str] = Field(default_factory=list)
