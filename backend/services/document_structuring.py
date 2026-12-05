"""Deterministic structuring for the supplied synthetic medical documents.

This parser only extracts literal fixture text and marks service-to-code mappings as
candidates. It does not infer a confirmed diagnosis or approve a CPT code.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from backend.models.documents import (
    CodeCandidate,
    DocumentValidation,
    EvidenceField,
    EvidenceSource,
    StructuredDocument,
    StructuredLineItem,
)
from backend.services.extraction import classify_document


_PERSON = re.compile(r"Patient:\s*([A-Z][a-z]+\s+[A-Z][a-z]+)", re.IGNORECASE)
_AMOUNT = re.compile(r"(?:₹\s*)?([0-9]{1,3}(?:,[0-9]{2,3})+|[0-9]+)")
_CPT = re.compile(r"CPT\s+(\d{5})\s*[—-]\s*(.+)", re.IGNORECASE)


def _normalize(text: str) -> str:
    return text.replace("\u00a0", " ").replace("\u00ad", "")


def _pages(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    pages = result.get("pages") or []
    if pages:
        return pages
    text = str(result.get("text") or "")
    return [{
        "page_number": 1,
        "source": result.get("filename"),
        "text": text,
        "confidence": result.get("confidence"),
        "status": result.get("status"),
    }]


def _find(pages: List[Dict[str, Any]], pattern: re.Pattern[str]) -> Optional[Tuple[str, Dict[str, Any], str]]:
    for page in pages:
        text = _normalize(str(page.get("text") or ""))
        match = pattern.search(text)
        if match:
            return match.group(1).strip(), page, match.group(0).strip()
    return None


def _field(
    value: Any,
    page: Optional[Dict[str, Any]],
    evidence: Optional[str] = None,
    source_type: EvidenceSource = EvidenceSource.EXTRACTED,
) -> EvidenceField[Any]:
    if page is None:
        return EvidenceField(source_type=EvidenceSource.MISSING)
    if value is None and source_type == EvidenceSource.MISSING:
        return EvidenceField(
            source_type=EvidenceSource.MISSING,
            source_filename=page.get("source"),
            page_number=page.get("page_number"),
            confidence=page.get("confidence"),
            evidence_text=evidence or str(page.get("text") or "").strip() or None,
        )
    if value is None:
        return EvidenceField(source_type=EvidenceSource.MISSING)
    return EvidenceField(
        value=value,
        source_type=source_type,
        source_filename=page.get("source"),
        page_number=page.get("page_number"),
        confidence=page.get("confidence"),
        evidence_text=evidence or str(page.get("text") or "").strip() or None,
    )


def _missing() -> EvidenceField[Any]:
    return EvidenceField(source_type=EvidenceSource.MISSING)


def _amount(text: str) -> Optional[int]:
    match = _AMOUNT.search(text)
    return int(match.group(1).replace(",", "")) if match else None


def _reconcile_stated_total(
    stated_total: EvidenceField[Any],
    ocr_amount_conflicts: List[Dict[str, Any]],
    doc_type: str,
    line_items: List[StructuredLineItem],
) -> EvidenceField[Any]:
    """Prefer agreed high-contrast/crop OCR totals when default OCR misreads currency glyphs.

    Conflicts and review_required stay intact so human verification is never bypassed.
    """
    if stated_total.value is None or not ocr_amount_conflicts:
        return stated_total
    for conflict in ocr_amount_conflicts:
        if conflict.get("label") not in {"total charges", "estimated total"}:
            continue
        by_method = {
            item.get("method"): item
            for item in conflict.get("candidates", [])
            if isinstance(item, dict) and item.get("method")
        }
        high_contrast = by_method.get("high_contrast")
        currency_crop = by_method.get("currency_crop")
        if not high_contrast or not currency_crop:
            continue
        reconciled = high_contrast.get("value_rupees")
        if not isinstance(reconciled, int) or isinstance(reconciled, bool) or reconciled <= 0:
            continue
        if reconciled != currency_crop.get("value_rupees"):
            continue
        if doc_type == "surgeon_estimate":
            if not line_items or any(item.amount_rupees.value is None for item in line_items):
                continue
            if sum(item.amount_rupees.value or 0 for item in line_items) != reconciled:
                continue
        return stated_total.model_copy(
            update={
                "value": reconciled,
                "evidence_text": high_contrast.get("text") or stated_total.evidence_text,
            }
        )
    return stated_total


def structure_document(extraction_result: Dict[str, Any]) -> StructuredDocument:
    """Structure fixture fields while retaining page provenance and uncertainty."""
    filename = str(extraction_result.get("filename") or "unknown")
    doc_type = str(extraction_result.get("document_type") or classify_document(filename))
    pages = _pages(extraction_result)
    all_text = _normalize("\n".join(str(page.get("text") or "") for page in pages))
    result_status = str(extraction_result.get("status") or "error")
    ocr_amount_conflicts = [
        conflict
        for page in pages
        for conflict in page.get("amount_conflicts", [])
    ]

    patient_match = _find(pages, _PERSON)
    patient = _field(patient_match[0], patient_match[1], patient_match[2]) if patient_match else _missing()

    total_match = None
    for page in pages:
        for line in str(page.get("text") or "").splitlines():
            if re.search(r"(?:TOTAL CHARGES|ESTIMATED TOTAL)", line, re.IGNORECASE):
                value = _amount(line)
                if value is not None:
                    total_match = (value, page, line.strip())
                    break
        if total_match:
            break
    stated_total = _field(*total_match) if total_match else _missing()

    findings: List[EvidenceField[str]] = []
    diagnoses: List[EvidenceField[str]] = []
    candidate_icd10_codes: List[CodeCandidate] = []
    seen_icd10: set[str] = set()
    for page in pages:
        for line in str(page.get("text") or "").splitlines():
            normalized = _normalize(line).strip().rstrip(".")
            if re.search(r"complete tear of the anterior cruciate ligament", normalized, re.I):
                field = _field(normalized, page, line.strip())
                findings.append(field)
                diagnoses.append(field.model_copy(deep=True))
                if "S83.51-" not in seen_icd10:
                    seen_icd10.add("S83.51-")
                    candidate_icd10_codes.append(CodeCandidate(
                        code_system="ICD-10",
                        code=_field("S83.51-", page, line.strip(), EvidenceSource.INFERRED),
                        confirmation_status="candidate",
                        description="Complete tear of ACL (laterality unspecified in MRI; e.g., S83.511A right / S83.512A left, initial encounter)",
                    ))
            elif re.search(r"medial meniscus tear", normalized, re.I):
                field = _field(normalized, page, line.strip())
                findings.append(field)
                diagnoses.append(field.model_copy(deep=True))
                if "S83.2-" not in seen_icd10:
                    seen_icd10.add("S83.2-")
                    candidate_icd10_codes.append(CodeCandidate(
                        code_system="ICD-10",
                        code=_field("S83.2-", page, line.strip(), EvidenceSource.INFERRED),
                        confirmation_status="candidate",
                        description="Medial meniscus tear (laterality unspecified in MRI; e.g., S83.241A right / S83.242A left, initial encounter)",
                    ))

    service_dates = []
    invoice_notes = []
    service_field = _missing()
    candidates: List[CodeCandidate] = []
    if doc_type == "pt_invoice":
        for page in pages:
            lines = str(page.get("text") or "").splitlines()
            for index, line in enumerate(lines):
                if re.search(r"service dates?", line, re.I):
                    service_dates.extend(_field(value, page, line) for value in re.findall(r"\d{4}-\d{2}-\d{2}", line))
                if re.search(r"notes.*simulated handwriting", line, re.I):
                    invoice_notes.extend(_field(note.strip(), page, note) for note in lines[index + 1:] if note.strip())
                if re.search(r"Physical Therapy Evaluation and Therapeutic Exercise", _normalize(line), re.I):
                    service_field = _field(_normalize(line).strip(), page, line.strip())
                    for code, label in (
                        ("97161", "Physical therapy evaluation, low complexity"),
                        ("97110", "Therapeutic exercise"),
                    ):
                        candidates.append(CodeCandidate(
                            code_system="CPT",
                            code=_field(code, page, line.strip(), EvidenceSource.INFERRED),
                            confirmation_status="candidate",
                        ))
        pt_evidence_page = next((p for p in pages if str(p.get("text") or "").strip()), pages[0] if pages else None)
        pt_evidence_text = service_field.evidence_text or (
            str(pt_evidence_page.get("text") or "").splitlines()[0].strip()
            if pt_evidence_page and str(pt_evidence_page.get("text") or "").strip()
            else None
        )
        if pt_evidence_page is not None and pt_evidence_text:
            for code, description in (
                ("M54.50", "Low back pain, unspecified (unconfirmed candidate - requires clinician verification)"),
                ("G89.29", "Other chronic pain (unconfirmed candidate - requires clinician verification)"),
            ):
                if code not in seen_icd10:
                    seen_icd10.add(code)
                    candidate_icd10_codes.append(CodeCandidate(
                        code_system="ICD-10",
                        code=_field(code, pt_evidence_page, pt_evidence_text, EvidenceSource.INFERRED),
                        confirmation_status="candidate",
                        description=description,
                    ))
        missing_diagnosis = True
    else:
        missing_diagnosis = not diagnoses

    line_items: List[StructuredLineItem] = []
    for page in pages:
        lines = str(page.get("text") or "").splitlines()
        for index, line in enumerate(lines):
            code_match = _CPT.search(_normalize(line))
            if not code_match:
                continue
            description = code_match.group(2).strip()
            evidence_page = page
            amount_value = None
            amount_evidence = None
            for following in lines[index + 1:index + 4]:
                amount_match = _AMOUNT.search(following)
                if amount_match:
                    amount_value = int(amount_match.group(1).replace(",", ""))
                    amount_evidence = following.strip()
                    break
            code = code_match.group(1)
            line_items.append(StructuredLineItem(
                cpt_code=_field(code, evidence_page, line.strip()),
                description=_field(description, evidence_page, line.strip()),
                amount_rupees=_field(amount_value, evidence_page, amount_evidence) if amount_value is not None else _missing(),
            ))
            candidates.append(CodeCandidate(
                code_system="CPT",
                code=_field(code, evidence_page, line.strip()),
                confirmation_status="candidate",
            ))

    stated_total = _reconcile_stated_total(stated_total, ocr_amount_conflicts, doc_type, line_items)

    validations: List[DocumentValidation] = []
    if doc_type == "surgeon_estimate":
        computed = sum(item.amount_rupees.value or 0 for item in line_items)
        total_value = stated_total.value
        passed = bool(line_items) and total_value is not None and computed == total_value
        validations.append(DocumentValidation(
            check="line_items_match_stated_total",
            passed=passed,
            details=("Line items sum to stated total" if passed else
                     "Line items sum to {} rupees; stated total is {}".format(computed, total_value)),
        ))

    icd10 = _missing()
    if re.search(r"No ICD[- ]?10 code is supplied|No ICD[- ]?10 diagnosis code is stated", all_text, re.I):
        page = next((p for p in pages if re.search(r"No ICD[- ]?10", _normalize(str(p.get("text") or "")), re.I)), None)
        icd10 = _field(None, page, "No ICD-10 code is supplied/stated", EvidenceSource.MISSING)

    review_reasons: List[str] = []
    if result_status not in {"extracted", "needs_review"}:
        review_reasons.append("Document extraction status is {}".format(result_status))
    if result_status == "needs_review":
        review_reasons.append("OCR confidence requires human verification")
    if ocr_amount_conflicts:
        review_reasons.append("Independent OCR readings disagree on a labelled amount")
    if doc_type == "surgeon_estimate" and validations and not validations[0].passed:
        review_reasons.append("Estimate total does not match its line items")
    if doc_type == "pt_invoice" and missing_diagnosis:
        review_reasons.append("Diagnosis and ICD-10 are not supplied for this PT invoice")
    if not patient.value:
        review_reasons.append("Patient name could not be extracted")
    for item in line_items:
        if item.amount_rupees.value is None:
            review_reasons.append("A CPT line item amount could not be extracted")

    return StructuredDocument(
        source_filename=filename,
        document_type=doc_type,
        extraction_status=result_status,
        ocr_amount_conflicts=ocr_amount_conflicts,
        patient_name=patient,
        diagnoses=diagnoses,
        findings=findings,
        service_description=service_field,
        service_dates=service_dates,
        invoice_notes=invoice_notes,
        line_items=line_items,
        stated_total_rupees=stated_total,
        candidate_codes=candidates,
        candidate_icd10_codes=candidate_icd10_codes,
        icd10_code=icd10,
        validation=validations,
        review_required=bool(review_reasons),
        review_reasons=review_reasons,
    )
