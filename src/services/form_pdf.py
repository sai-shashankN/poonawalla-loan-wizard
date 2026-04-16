from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas


def generate_application_pdf(form_data: dict, output_path: str) -> str:
    """Generate a printable PDF of the loan application form."""

    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    canvas = pdf_canvas.Canvas(str(target), pagesize=A4)
    width, height = A4
    margin_x = 18 * mm
    top_y = height - 18 * mm
    line_height = 6.5 * mm

    def draw_line(label: str, value: Any = None, *, bold: bool = False) -> None:
        nonlocal top_y
        if top_y < 18 * mm:
            canvas.showPage()
            top_y = height - 18 * mm
        canvas.setFont("Helvetica-Bold" if bold else "Helvetica", 11 if bold else 10)
        text = label if value is None else f"{label}: {_display(value)}"
        canvas.drawString(margin_x, top_y, text)
        top_y -= line_height

    editable = form_data.get("editable_fields", {})
    evidence = form_data.get("evidence_panel", {})
    offers = evidence.get("offers", [])

    canvas.setTitle("Poonawalla Fincorp Loan Application Form")
    draw_line("Poonawalla Fincorp - Loan Application Form", bold=True)
    draw_line(
        "Generated on",
        datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    )
    draw_line("Application ID", form_data.get("application_id"))
    draw_line("Session ID", form_data.get("session_id"))
    top_y -= 2 * mm

    draw_line("Section 1: Personal Details", bold=True)
    draw_line("Name", editable.get("full_name"))
    draw_line("Age", editable.get("declared_age"))
    draw_line("Email", editable.get("customer_email"))
    draw_line("Contact", editable.get("customer_mobile"))
    top_y -= 2 * mm

    draw_line("Section 2: Employment and Income", bold=True)
    draw_line("Employment type", editable.get("employment_type"))
    draw_line("Employer", editable.get("employer_name"))
    draw_line("Monthly income", editable.get("monthly_income_declared"))
    top_y -= 2 * mm

    draw_line("Section 3: Loan Request", bold=True)
    draw_line("Purpose", editable.get("loan_purpose"))
    draw_line("Requested amount", editable.get("requested_amount"))
    draw_line("Tenure", editable.get("requested_tenure_months"))
    top_y -= 2 * mm

    draw_line("Section 4: Consent Record", bold=True)
    draw_line("Status", editable.get("consent_status"))
    draw_line("Text", editable.get("consent_text"))
    draw_line("Timestamp", editable.get("consent_timestamp"))
    top_y -= 2 * mm

    draw_line("Section 5: Assessment Summary", bold=True)
    draw_line("Decision", evidence.get("risk_assessment", {}).get("decision_status"))
    draw_line("Risk band", evidence.get("risk_assessment", {}).get("risk_band"))
    draw_line("Bureau score", evidence.get("bureau_summary", {}).get("score"))
    top_y -= 2 * mm

    draw_line("Section 6: Offer Summary", bold=True)
    if offers:
        for offer in offers:
            draw_line(
                f"Offer {offer.get('offer_rank', '-')}",
                (
                    f"{_display(offer.get('eligible_min_amount'))} to "
                    f"{_display(offer.get('eligible_max_amount'))}, "
                    f"tenure {', '.join(str(item) for item in offer.get('tenure_options', [])) or 'N/A'} months, "
                    f"APR {offer.get('interest_rate_range', {}).get('min_apr', 'N/A')}%-"
                    f"{offer.get('interest_rate_range', {}).get('max_apr', 'N/A')}%"
                ),
            )
            emi_options = offer.get("emi_options", [])
            if emi_options:
                first_emi = emi_options[0]
                draw_line(
                    "EMI example",
                    (
                        f"Amount {_display(first_emi.get('amount'))}, "
                        f"tenure {_display(first_emi.get('tenure_months'))} months, "
                        f"APR {_display(first_emi.get('annual_rate'))}%, "
                        f"EMI {_display(first_emi.get('emi'))}"
                    ),
                )
    else:
        draw_line("Offers", "No offers generated")

    footer_text = (
        "Auto-generated from video call onboarding session. Alternate data and evidence "
        "available in digital dashboard."
    )
    canvas.setFont("Helvetica-Oblique", 9)
    canvas.drawString(margin_x, 12 * mm, footer_text)
    canvas.save()
    return str(target)


def _display(value: Any) -> str:
    if value in (None, "", []):
        return "N/A"
    return str(value)
