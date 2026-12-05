"""Pre-authorization letter and patient-friendly audio briefing generators."""

from __future__ import annotations

from datetime import date
from dataclasses import dataclass
from html import escape
from io import BytesIO
from typing import Any, Dict, List, Optional, Protocol

from backend.services.money import paise_to_inr_str


MISSING_FIELD_LABELS = {
    "icd10": "ICD-10",
    "member_id": "Member ID",
    "surgeon": "Treating surgeon",
    "hospital": "Hospital",
    "estimated_total": "Estimated total",
}


def _missing_fields_text(fields: List[str]) -> str:
    return "; ".join(MISSING_FIELD_LABELS.get(value, value.replace("_", " ").title()) for value in fields)


def _draft_rationale(findings: list[str] | None, procedures: list[dict] | None) -> str:
    if not findings or not procedures:
        return "MISSING - verified findings or procedures were not supplied."
    finding_text = " ".join(findings).lower()
    codes = {str(item.get("code") or "") for item in procedures}
    links: list[str] = []
    if "anterior cruciate ligament" in finding_text or "acl" in finding_text:
        if "29888" in codes:
            links.append("MRI-confirmed complete ACL tear corresponds to requested arthroscopic ACL reconstruction (CPT 29888)")
    if "medial meniscus" in finding_text:
        if "29881" in codes:
            links.append("MRI-confirmed medial meniscus tear corresponds to requested arthroscopic meniscectomy (CPT 29881)")
    summary = (
        "Medical-necessity summary: " + "; ".join(links) + ". "
        if links
        else "The MRI findings support review of the procedures requested in the surgeon estimate. "
    )
    return (
        summary
        + "Independent treating-clinician justification is not supplied; treating-clinician sign-off is required."
    )


def _format_icd10_lines(
    confirmed_icd10_codes: Optional[List[str]] = None,
    candidate_icd10_codes: Optional[List[Dict[str, Any]]] = None,
) -> tuple[str, Optional[str]]:
    if confirmed_icd10_codes:
        return f"ICD-10 (human confirmed): {', '.join(confirmed_icd10_codes)}", None
    candidate_summary = None
    if candidate_icd10_codes:
        parts = []
        for item in candidate_icd10_codes:
            code = item.get("code")
            if isinstance(code, dict):
                code = code.get("value")
            if not code:
                continue
            desc = item.get("description")
            parts.append(f"{code} ({desc})" if desc else str(code))
        if parts:
            candidate_summary = "Candidate ICD-10 (CANDIDATE - REQUIRES CLINICIAN CONFIRMATION): " + "; ".join(parts)
    return "ICD-10: MISSING (not supplied in the provided documents)", candidate_summary


def build_preauth_letter_text(
    insurer: str,
    designation: str,
    patient_name: str,
    estimated_total_paise: int | None,
    missing_fields: List[str],
    findings: List[str] | None = None,
    line_items: List[Dict[str, Any]] | None = None,
    member_id: str = "MISSING",
    policy_id: str = "MISSING",
    policyholder_name: str = "MISSING",
    mri_source: str = "MISSING",
    estimate_source: str = "MISSING",
    confirmed_icd10_codes: Optional[List[str]] = None,
    candidate_icd10_codes: Optional[List[Dict[str, Any]]] = None,
    secondary_requires_primary_eob: bool = True,
    primary_insurer_name: str = "Insurer2 (Plan B)",
) -> str:
    """Generate an insurer-specific pre-authorization letter draft (never claims approval)."""
    missing_str = _missing_fields_text(missing_fields) if missing_fields else "None"
    icd10_line, candidate_icd10_line = _format_icd10_lines(confirmed_icd10_codes, candidate_icd10_codes)
    procedure_lines = "\n".join(
        "- CPT {code}: {description} - {amount}".format(
            code=item.get("code") or "MISSING",
            description=item.get("description") or "MISSING",
            amount=paise_to_inr_str(int(item["amount_rupees"]) * 100)
            if item.get("amount_rupees") is not None else "MISSING",
        )
        for item in (line_items or [])
    ) or "MISSING (no validated procedure line items)"
    cob_line = (
        f"COB Prerequisite: Attach primary insurer EOB from {primary_insurer_name} "
        f"(secondary_requires_primary_eob: true).\n"
        if designation.lower() == "secondary" and secondary_requires_primary_eob
        else ""
    )
    candidate_block = f"{candidate_icd10_line}\n" if candidate_icd10_line else ""
    return (
        f"PRE-AUTHORIZATION REQUEST (DRAFT)\n"
        f"Date: {date.today().isoformat()}\n"
        f"To: {insurer} ({designation.upper()} coverage per configured mock rule)\n"
        f"Patient: {patient_name}\n"
        f"Policyholder (fictional): {policyholder_name}\n"
        f"MRI evidence source: {mri_source}\n"
        f"Clinical Findings: {'; '.join(findings) if findings else 'MISSING'}\n"
        f"{icd10_line}\n"
        f"{candidate_block}"
        f"Clinical rationale: {_draft_rationale(findings, line_items)}\n"
        f"{cob_line}"
        f"Requested Procedures:\n{procedure_lines}\n"
        f"Estimated Total Cost: {paise_to_inr_str(estimated_total_paise) if estimated_total_paise is not None else 'MISSING'}\n"
        f"Member ID: {member_id} | Policy ID: {policy_id} | Treating Surgeon: MISSING | Hospital: MISSING\n"
        f"Sources to attach: {mri_source}; {estimate_source}\n"
        f"Missing Information: {missing_str}\n"
        f"Status: DRAFT (not submitted; not approved)\n"
    )


def build_preauth_letter_pdf(
    insurer: str,
    designation: str,
    patient_name: str,
    estimated_total_paise: int | None,
    missing_fields: List[str],
    findings: List[str] | None = None,
    line_items: List[Dict[str, Any]] | None = None,
    member_id: str = "MISSING",
    policy_id: str = "MISSING",
    policyholder_name: str = "MISSING",
    mri_source: str = "MISSING",
    estimate_source: str = "MISSING",
    confirmed_icd10_codes: Optional[List[str]] = None,
    candidate_icd10_codes: Optional[List[Dict[str, Any]]] = None,
    secondary_requires_primary_eob: bool = True,
    primary_insurer_name: str = "Insurer2 (Plan B)",
) -> bytes:
    """Render a professional, insurer-specific draft PDF in memory."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title="{} pre-authorization draft".format(insurer),
        author="DuCO-Agent synthetic demo",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "LetterTitle", parent=styles["Title"], fontName="Helvetica-Bold",
        fontSize=17, leading=21, alignment=TA_LEFT, textColor=colors.HexColor("#17324d"),
        spaceAfter=4 * mm,
    )
    body_style = ParagraphStyle(
        "LetterBody", parent=styles["BodyText"], fontName="Helvetica",
        fontSize=9.5, leading=13, textColor=colors.HexColor("#243447"), spaceAfter=2.2 * mm,
    )
    small_style = ParagraphStyle(
        "LetterSmall", parent=body_style, fontSize=8, leading=10,
        textColor=colors.HexColor("#586879"),
    )

    story = [
        Paragraph("PRE-AUTHORIZATION REQUEST", title_style),
        Paragraph("DRAFT - NOT SUBMITTED - NOT APPROVED", ParagraphStyle(
            "DraftBanner", parent=body_style, fontName="Helvetica-Bold", fontSize=10,
            textColor=colors.HexColor("#8b3b18"), backColor=colors.HexColor("#fff1e7"),
            borderPadding=7, spaceAfter=5 * mm,
        )),
        Paragraph("Date: {}".format(date.today().isoformat()), small_style),
        Paragraph("To: {} ({})".format(escape(insurer), escape(designation.title()) + " coverage per fictional mock configuration"), body_style),
        Paragraph("Patient: {}".format(escape(patient_name)), body_style),
        Paragraph(f"Policyholder (fictional): {escape(policyholder_name)}", body_style),
        HRFlowable(width="100%", thickness=0.7, color=colors.HexColor("#d6dee7"), spaceBefore=1 * mm, spaceAfter=3 * mm),
        Paragraph("Clinical information", styles["Heading2"]),
        Paragraph(f"MRI evidence source: {escape(mri_source)}", body_style),
    ]
    for finding in findings or []:
        story.append(Paragraph("- {}".format(escape(finding)), body_style))
    if not findings:
        story.append(Paragraph("MISSING - no clinical findings were extracted", body_style))
    icd10_line, candidate_icd10_line = _format_icd10_lines(confirmed_icd10_codes, candidate_icd10_codes)
    story.append(Paragraph(escape(icd10_line), body_style))
    if candidate_icd10_line:
        story.append(Paragraph(escape(candidate_icd10_line), small_style))
    story.append(Paragraph(f"Clinical rationale: {escape(_draft_rationale(findings, line_items))}", body_style))
    if designation.lower() == "secondary" and secondary_requires_primary_eob:
        story.append(Paragraph(
            escape(
                f"COB Prerequisite: Attach primary insurer EOB from {primary_insurer_name} "
                f"(secondary_requires_primary_eob: true)."
            ),
            body_style,
        ))
    story.extend([
        Spacer(1, 2 * mm),
        Paragraph("Requested procedures", styles["Heading2"]),
    ])
    rows = [["CPT", "Procedure", "Estimated amount (INR)"]]
    for item in line_items or []:
        amount = item.get("amount_rupees")
        rows.append([
            escape(str(item.get("code") or "MISSING")),
            Paragraph(escape(str(item.get("description") or "MISSING")), body_style),
            Paragraph("INR {:,}".format(int(amount)) if amount is not None else "MISSING", body_style),
        ])
    if len(rows) == 1:
        rows.append(["MISSING", "No validated procedure line items", "MISSING"])
    procedures = Table(rows, colWidths=[23 * mm, 103 * mm, 42 * mm], repeatRows=1, hAlign="LEFT")
    procedures.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf0f6")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#17324d")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("LEADING", (0, 0), (-1, -1), 11),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#ccd5df")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([
        Spacer(1, 2 * mm), procedures,
        Spacer(1, 3 * mm),
        Paragraph("Estimated total: {}".format(
            "INR {:,}".format(int(estimated_total_paise / 100)) if estimated_total_paise is not None else "MISSING"
        ), ParagraphStyle(
            "Total", parent=body_style, fontName="Helvetica-Bold", fontSize=11,
            textColor=colors.HexColor("#176343"), spaceBefore=1 * mm,
        )),
        Paragraph(f"Member ID: {escape(member_id)}", body_style),
        Paragraph(f"Policy ID: {escape(policy_id)}", body_style),
        Paragraph("Treating surgeon: MISSING", body_style),
        Paragraph("Hospital: MISSING", body_style),
        Paragraph(f"Sources to attach: {escape(mri_source)}; {escape(estimate_source)}", body_style),
        Paragraph("Missing information", styles["Heading2"]),
        Paragraph(escape(_missing_fields_text(missing_fields)) if missing_fields else "None", body_style),
        Paragraph("Clinician sign-off and attachment checklist", styles["Heading2"]),
        Paragraph(
            "[ ] MRI report attached  |  [ ] Surgeon estimate attached"
            + ("  |  [ ] Primary insurer EOB attached" if designation.lower() == "secondary" else ""),
            small_style,
        ),
        Paragraph(
            "Treating clinician signature: ________________________   Date: ______________   Reg. ID: ______________",
            small_style,
        ),
        Spacer(1, 3 * mm),
        HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#d6dee7"), spaceBefore=1 * mm, spaceAfter=2 * mm),
        Paragraph("This is a fictional mock-policy draft for assessment purposes. It is not a coverage determination, submission, or approval.", small_style),
    ])
    document.build(story)
    return buffer.getvalue()


def build_audio_briefing_transcript(
    aarav_calc: Dict[str, Any],
    priya_calc: Dict[str, Any],
    preauth: Optional[List[Dict[str, Any]]] = None,
    payer_orders: Optional[Dict[str, Dict[str, Any]]] = None,
    household: Optional[Dict[str, Any]] = None,
) -> str:
    """Generate plain-language narration from the validated case snapshot."""
    determined = {"estimated", "confirmed"}

    def amount(value: Any) -> str:
        return paise_to_inr_str(value) if type(value) is int else "cannot be determined"

    def explain(patient: str, service: str, calculation: dict) -> str:
        order = (payer_orders or {}).get(f"{patient} Sen", {})
        status = calculation.get("status")
        billed = amount(calculation.get("billed_paise"))
        lines = [f"{patient}'s {service} bill is {billed}." if patient == "Aarav"
                 else f"For Priya, the {service} bill is {billed}."]
        for role in ("primary", "secondary"):
            payer = calculation.get(role, {})
            name = payer.get("insurer") or (order.get(role) or {}).get("insurer")
            payment = payer.get("payment_paise") if status in determined else None
            if name:
                responsibility = "looks at the bill first" if role == "primary" else "reviews what is left"
                lines.append(f"{name} is {patient}'s {role} insurer and {responsibility}.")
                if type(payment) is int:
                    lines.append(f"We {('estimate' if status == 'estimated' else 'can confirm')} its share at {amount(payment)}.")
        if status not in determined:
            lines.append(f"We do not have enough information to say how much either plan would pay for {patient}.")
        oop = calculation.get("patient_responsibility_paise") if status in determined else None
        if type(oop) is int:
            lines.append(f"{patient}'s {status} out-of-pocket cost is {amount(oop)}.")
        else:
            lines.append(f"{patient}'s out-of-pocket cost cannot be determined.")
            friendly_fields = {"icd10": "a written diagnosis from the clinic", "pt_treatment_coverage": "physical therapy coverage"}
            missing = [friendly_fields.get(item, item.replace("_", " ").replace(":", " for "))
                       for item in calculation.get("missing_fields", [])]
            if missing:
                lines.append(f"Still needed: {', '.join(missing)}.")
        return " ".join(lines)

    if preauth is None:
        preauth_summary = "Pre-authorization letters are drafts."
    elif preauth:
        preauth_summary = "For the surgery paperwork, here is the mock pre-authorization status. " + ". ".join(
            f"{item['insurer']}: {item['status'].replace('_', ' ')}" for item in preauth
        ) + "."
    else:
        preauth_summary = "No pre-authorization draft is available for this run."

    lines = [
        "Hello Aarav and Priya. Let us go through your two bills. These estimates use fictional plans and do not guarantee payment.",
        explain("Aarav", "surgery", aarav_calc),
        explain("Priya", "physical therapy", priya_calc),
    ]
    if household is not None:
        lines.append(f"Household billed expenses total {amount(household.get('billed_paise'))}.")
        oop = household.get("patient_responsibility_paise")
        lines.append(f"Household out-of-pocket cost {'is ' if type(oop) is int else ''}{amount(oop)}.")
    lines.append(preauth_summary)
    if priya_calc.get("status") not in determined:
        lines.append("Next, ask the clinic for Priya's documented diagnosis and check physical therapy coverage.")
    if any(item["status"] in {"rejected", "clarification_required"} for item in preauth or []):
        lines.append("Review the mock insurer's response and address its requested changes before proceeding.")
    elif any(item["status"] == "pending" for item in preauth or []):
        lines.append("Check the mock pre-authorization status before proceeding.")
    elif any(item["status"] == "draft" for item in preauth or []):
        lines.append("Review the surgery drafts and fill in the missing details before submitting them.")
    else:
        lines.append("Review the case report for outstanding information.")
    return " ".join(lines)


@dataclass(frozen=True)
class SynthesizedAudio:
    """Raw audio bytes and truthful format metadata supplied by an injected provider."""

    content: bytes
    mime_type: str
    file_extension: str
    provider: str | None = None
    voice: str | None = None
    voice_id: str | None = None
    cues: tuple[tuple[float, str], ...] = ()


class SpeechUnavailable(RuntimeError):
    """An expected synthesis failure with a patient-safe public message."""


class TextToSpeechProvider(Protocol):
    """Provider contract; no concrete external provider is selected by this project."""

    def synthesize(self, transcript: str) -> SynthesizedAudio: ...


def build_audio_briefing_response(
    aarav_calc: Dict[str, Any],
    priya_calc: Dict[str, Any],
    provider: Optional[TextToSpeechProvider] = None,
    preauth: Optional[List[Dict[str, Any]]] = None,
    payer_orders: Optional[Dict[str, Dict[str, Any]]] = None,
    household: Optional[Dict[str, Any]] = None,
    fallback_provider: TextToSpeechProvider | None = None,
    fallback_reason: str | None = None,
) -> Dict[str, Any]:
    """Keep the transcript usable if the local speech engine cannot produce audio."""
    transcript = build_audio_briefing_transcript(aarav_calc, priya_calc, preauth, payer_orders, household)
    fallback = {
        "transcript": transcript, "transcript_available": bool(transcript),
        "audio_available": False, "audio_mime_type": None, "audio_format": None,
        "audio_data": None, "audio_encoding": None,
        "audio_provider": None, "audio_voice": None, "audio_voice_id": None, "audio_cues": [],
        "audio_fallback": False, "audio_fallback_reason": None,
        "audio_reason": "Local speech is disabled. Enable it on a supported Windows backend.",
    }
    reason = fallback_reason
    for engine, is_secondary in ((provider, False), (fallback_provider, True)):
        if engine is None:
            continue
        try:
            audio = engine.synthesize(transcript)
            extension = audio.file_extension.lower().lstrip(".")
            if (not audio.content or not audio.mime_type.startswith("audio/")
                    or not audio.mime_type.partition("/")[2].strip() or not extension.isalnum()):
                raise ValueError("Invalid audio metadata")
        except Exception as exc:
            if not is_secondary:
                reason = str(exc) if isinstance(exc, SpeechUnavailable) else "Speech could not generate audio."
            continue
        return {
            **fallback, "audio_available": True, "audio_mime_type": audio.mime_type,
            "audio_format": extension, "audio_data": audio.content,
            "audio_encoding": "base64", "audio_reason": None,
            "audio_provider": audio.provider, "audio_voice": audio.voice, "audio_voice_id": audio.voice_id,
            "audio_cues": [{"start": start, "text": text} for start, text in audio.cues],
            "audio_fallback": is_secondary, "audio_fallback_reason": reason if is_secondary else None,
        }
    if reason:
        fallback["audio_reason"] = f"{reason} The transcript is available."
    return fallback
