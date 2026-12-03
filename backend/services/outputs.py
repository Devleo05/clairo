"""Pre-authorization letter and patient-friendly audio briefing generators."""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List

from backend.services.money import paise_to_inr_str


def build_preauth_letter_text(
    insurer: str,
    designation: str,
    patient_name: str,
    estimated_total_paise: int,
    missing_fields: List[str],
) -> str:
    """Generate an insurer-specific pre-authorization letter draft (never claims approval)."""
    missing_str = ", ".join(missing_fields) if missing_fields else "None"
    return (
        f"PRE-AUTHORIZATION REQUEST (DRAFT)\n"
        f"Date: {date.today().isoformat()}\n"
        f"To: {insurer} ({designation.upper()} coverage per configured mock rule)\n"
        f"Patient: {patient_name}\n"
        f"Diagnosis: Complete ACL tear; medial meniscus tear (ICD-10: MISSING)\n"
        f"Requested Procedures: CPT 29888 (ACL reconstruction), CPT 29881 (Knee arthroscopy with meniscectomy)\n"
        f"Estimated Total Cost: {paise_to_inr_str(estimated_total_paise)}\n"
        f"Treating Surgeon: MISSING | Hospital: MISSING\n"
        f"Attachments: MRI report, Surgeon estimate\n"
        f"Missing Information: {missing_str}\n"
        f"Status: DRAFT (not submitted; not approved)\n"
    )


def build_audio_briefing_transcript(
    aarav_calc: Dict[str, Any],
    priya_calc: Dict[str, Any],
) -> str:
    """Generate a plain-language audio briefing transcript grounded in validated calculations."""
    prim = aarav_calc.get("primary", {})
    sec = aarav_calc.get("secondary", {})
    oop = paise_to_inr_str(aarav_calc.get("patient_responsibility_paise", 0))
    prim_pay = paise_to_inr_str(prim.get("payment_paise", 0))
    sec_pay = paise_to_inr_str(sec.get("payment_paise", 0))
    billed = paise_to_inr_str(aarav_calc.get("billed_paise", 0))

    return (
        f"Hello Aarav and Priya. Here is your dual-coverage summary based on fictional mock policy rules. "
        f"For Aarav's knee surgery estimated at {billed}, {prim.get('insurer')} is primary and is estimated to pay {prim_pay}. "
        f"{sec.get('insurer')} is secondary and is estimated to pay {sec_pay}. "
        f"Your estimated out-of-pocket cost for the surgery is {oop}. "
        f"For Priya's physical therapy invoice of {paise_to_inr_str(priya_calc.get('billed_paise', 0))}, "
        f"the final out-of-pocket amount cannot be determined yet because the ICD-10 diagnosis code and PT coverage rules are missing. "
        f"Two pre-authorization letter drafts have been prepared for Insurer1 and Insurer2; neither is approved yet. "
        f"Next step: supply the missing surgeon, hospital, and ICD-10 details before submitting."
    )
