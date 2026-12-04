"""Convert structured document records into claim facts without estimating missing data."""

from __future__ import annotations

from typing import Any, Dict, List
import re


def claims_from_documents(documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Build the Sen claims from validated document records, retaining source references."""
    by_type = {doc.get("document_type"): doc for doc in documents}
    claims: List[Dict[str, Any]] = []

    estimate = by_type.get("surgeon_estimate")
    mri = by_type.get("mri_report")
    if estimate:
        total = estimate.get("stated_total_rupees", {}).get("value")
        lines = estimate.get("line_items", [])
        claims.append({
            "claim_id": "CLM-AARAV-ACL",
            "patient": (estimate.get("patient_name") or {}).get("value"),
            "kind": "surgery",
            "billed_paise": int(total * 100) if total is not None else None,
            "stated_total_paise": int(total * 100) if total is not None else None,
            "computed_total_paise": sum(
                int((line.get("amount_rupees") or {}).get("value") or 0) * 100 for line in lines
            ),
            # Codes stay candidates until a checkpoint records explicit human confirmation.
            "cpts": [],
            "candidate_cpts": [
                (line.get("cpt_code") or {}).get("value") for line in lines
                if (line.get("cpt_code") or {}).get("value")
            ],
            "diagnoses": [field.get("value") for field in (mri or {}).get("findings", [])],
            "line_items": [
                {
                    "code": (line.get("cpt_code") or {}).get("value"),
                    "description": (line.get("description") or {}).get("value"),
                    "amount_rupees": (line.get("amount_rupees") or {}).get("value"),
                }
                for line in lines
            ],
            "missing_fields": [] if mri and mri.get("findings") else ["clinical_findings"],
            "source_documents": [estimate.get("source_filename")]
            + ([mri.get("source_filename")] if mri else []),
            "provenance": "structured_documents",
        })

    invoice = by_type.get("pt_invoice")
    if invoice:
        total = invoice.get("stated_total_rupees", {}).get("value")
        claims.append({
            "claim_id": "CLM-PRIYA-PT",
            "patient": (invoice.get("patient_name") or {}).get("value"),
            "kind": "physical_therapy",
            "billed_paise": int(total * 100) if total is not None else None,
            "stated_total_paise": int(total * 100) if total is not None else None,
            "computed_total_paise": int(total * 100) if total is not None else None,
            "cpts": [],
            "candidate_cpts": [
                candidate.get("code", {}).get("value")
                for candidate in invoice.get("candidate_codes", [])
            ],
            "diagnoses": [],
            "missing_fields": ["icd10", "pt_treatment_coverage"],
            "service_description": (invoice.get("service_description") or {}).get("value"),
            "source_documents": [invoice.get("source_filename")],
            "provenance": "structured_documents",
        })
    return claims


def parse_query_intents(query: str) -> list[str]:
    """Identify supported requests without using the transcript as claim evidence."""
    patterns = {
        "surgery": r"knee|surg\w*|operat\w*",
        "physical_therapy": r"physical therapy|\bPT\b",
        "payer_order": r"pays? first|primary|secondary",
        "patient_cost": r"out of (?:our |my |your )?(?:own )?pocket|\bOOP\b",
        "preauth": r"pre[ -]?auth\w*",
    }
    return [intent for intent, pattern in patterns.items() if re.search(pattern, query, re.IGNORECASE)]
