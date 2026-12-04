"""Financial summary and downloadable report from a released case snapshot."""
from html import escape
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.models.state import CaseState
from backend.services.money import paise_to_inr_str


FINANCIAL_FIELDS = {
    "billed_paise": "Billed expenses",
    "eligible_paise": "Eligible expenses",
    "primary_payment_paise": "Primary payment",
    "secondary_payment_paise": "Secondary payment",
    "patient_responsibility_paise": "Patient responsibility",
}


def financial_summary(state: CaseState) -> dict | None:
    if state.status != "completed" or state.current_node != "done" or not state.calculations:
        return None
    claims = {claim["claim_id"]: claim for claim in state.claims}
    decisions = {decision["patient"]: decision for decision in state.cob_decisions}
    rows = []
    for calc in state.calculations:
        claim = claims[calc["claim_id"]]
        decision = decisions.get(claim["patient"], {})
        rows.append({
            **calc,
            "patient": claim["patient"],
            "kind": claim["kind"],
            "payer_order": decision,
            "primary_payment_paise": calc.get("primary", {}).get("payment_paise"),
            "secondary_payment_paise": calc.get("secondary", {}).get("payment_paise"),
        })
    totals = {}
    for field in FINANCIAL_FIELDS:
        amounts = [row.get(field) for row in rows]
        totals[field] = sum(amounts) if all(type(value) is int for value in amounts) else None
    return {"claims": rows, "household": totals}


def _amount(value: int | None) -> str:
    return "Cannot be determined" if value is None else paise_to_inr_str(value).replace("₹", "INR ")


def build_case_report(state: CaseState, summary: dict) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=42, rightMargin=42,
                            topMargin=42, bottomMargin=44, title="DuCO-Agent case report")
    styles = getSampleStyleSheet()
    story = []

    def paragraph(value: str, style: str = "BodyText") -> None:
        story.append(Paragraph(escape(value), styles[style]))

    def table(rows: list[list[str]], widths: list[float]) -> None:
        cells = [[Paragraph(escape(str(value)), styles["BodyText"]) for value in row] for row in rows]
        story.extend([Table(cells, colWidths=widths, repeatRows=1, style=TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DCE7F4")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ])), Spacer(1, 8)])

    paragraph("DuCO-Agent case report", "Title")
    paragraph("Synthetic assessment case. Financial estimates use fictional policies.")
    paragraph(f"Case {state.case_id} | Run {state.run_id}")
    paragraph("Financial breakdown", "Heading2")
    rows = summary["claims"]
    table(
        [["Amount", *(row["patient"] for row in rows), "Household"]] + [
            [label, *(_amount(row.get(field)) for row in rows), _amount(summary["household"][field])]
            for field, label in FINANCIAL_FIELDS.items()
        ],
        [130, *([379 / (len(rows) + 1)] * (len(rows) + 1))],
    )
    for row in rows:
        order = row["payer_order"]
        paragraph(f"{row['patient']} | {row['status'].replace('_', ' ')}", "Heading3")
        if order.get("primary") and order.get("secondary"):
            paragraph(f"Primary {order['primary']['insurer']}, secondary {order['secondary']['insurer']}. {order['rationale']}")
        if row.get("missing_fields"):
            paragraph("Open items: " + ", ".join(row["missing_fields"]))
        for step in row.get("steps", []):
            paragraph(step)
        if row.get("line_items"):
            table(
                [["CPT", "Billed", "Primary", "Secondary", "Patient"]] + [
                    [line["cpt"], *(_amount(line[field]) for field in (
                        "billed_paise", "primary_payment_paise", "secondary_payment_paise", "patient_responsibility_paise"
                    ))] for line in row["line_items"]
                ], [57, 113, 113, 113, 113],
            )
    paragraph("Input and clinical evidence", "Heading2")
    paragraph("Request intents: " + (", ".join(state.query_intents) or "none recorded"))
    if not state.documents:
        paragraph("Built-in Sen scenario facts were used.")
    for document in state.documents:
        paragraph(f"{document['source_filename']} | {document['document_type']} | {document['extraction_status']}")
        for field in [document.get("patient_name"), document.get("stated_total_rupees"), *document.get("findings", [])]:
            if field and field.get("value") is not None:
                text = str(field["value"]) if type(field["value"]) is not int else _amount(field["value"] * 100)
                paragraph(f"{text} | page {field.get('page_number') or '?'} | {field['source_type']}")
    for filename, review in state.document_reviews.items():
        if total := review.get("human_confirmed_total_rupees"):
            paragraph(f"Human-confirmed total for {filename}: {_amount(total * 100)}")
    paragraph("Pre-authorization", "Heading2")
    if not state.preauth:
        paragraph("No draft available in this run.")
    for entry in state.preauth:
        paragraph(f"{entry['insurer']} | {entry['coverage_designation']} | {entry['status'].replace('_', ' ')}")
        paragraph("Missing fields: " + (", ".join(entry["missing_fields"]) or "none"))
    paragraph("Validation and audit trail", "Heading2")
    for validation in state.validations:
        paragraph(f"{validation.check}: {validation.result} | {validation.details}")
    for event in state.audit:
        paragraph(f"{event.ts} | {event.node} | {event.event_type} | {event.details}", "Normal")

    def footer(canvas, document):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#475569"))
        canvas.drawString(42, 26, "DuCO-Agent | Synthetic case")
        canvas.drawRightString(A4[0] - 42, 26, str(document.page))

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
