import io
from datetime import date

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BRAND_NAVY = colors.HexColor("#0b3b69")
BRAND_BLUE = colors.HexColor("#0e7490")
BRAND_LIGHT = colors.HexColor("#f0f9ff")
BORDER_COLOR = colors.HexColor("#cbd5e1")
MUTED_TEXT = colors.HexColor("#475569")


def _pdf_currency(amount, symbol: str = "Rs. ") -> str:
    # ReportLab Helvetica built-in font does not render the Unicode Rupee glyph reliably.
    safe_sym = "Rs. " if symbol == "₹" else symbol
    try:
        return f"{safe_sym}{float(amount or 0):,.2f}"
    except (TypeError, ValueError):
        return f"{safe_sym}0.00"


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "CPTitle", parent=base["Heading1"], fontSize=18, textColor=BRAND_NAVY, spaceAfter=2
        ),
        "subtitle": ParagraphStyle(
            "CPSub", parent=base["Normal"], fontSize=9, textColor=MUTED_TEXT, spaceAfter=8
        ),
        "section": ParagraphStyle(
            "CPSec", parent=base["Heading3"], fontSize=11, textColor=BRAND_NAVY, spaceBefore=10, spaceAfter=4
        ),
        "normal": ParagraphStyle("CPNorm", parent=base["Normal"], fontSize=9.5, leading=13),
        "small": ParagraphStyle("CPSmall", parent=base["Normal"], fontSize=8.5, textColor=MUTED_TEXT, leading=11),
    }


def _header_block(config, doc_label: str, doc_code: str):
    st = _styles()
    left = [
        Paragraph(config.get("HOSPITAL_NAME", "CarePulse Multispecialty Hospital"), st["title"]),
        Paragraph(
            f"{config.get('HOSPITAL_ADDRESS', '')}<br/>"
            f"Phone: {config.get('HOSPITAL_PHONE', '')} | Email: {config.get('HOSPITAL_EMAIL', '')}",
            st["small"],
        ),
    ]
    right = [
        Paragraph(f"<b>{doc_label}</b>", ParagraphStyle("RLabel", fontSize=12, textColor=BRAND_BLUE, alignment=2)),
        Paragraph(f"<b>{doc_code}</b>", ParagraphStyle("RCode", fontSize=10, textColor=BRAND_NAVY, alignment=2)),
        Paragraph(f"Generated: {date.today().strftime('%d %b %Y')}", ParagraphStyle("RDate", fontSize=8.5, textColor=MUTED_TEXT, alignment=2)),
    ]
    tbl = Table([[left, right]], colWidths=[125 * mm, 55 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, 0), 1.5, BRAND_NAVY),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
            ]
        )
    )
    return tbl


def build_prescription_pdf(rx, config) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm)
    st = _styles()
    story = [_header_block(config, "PRESCRIPTION", rx.prescription_code), Spacer(1, 10)]

    info_data = [
        ["Patient:", rx.patient.user.full_name, "Patient ID:", rx.patient.patient_code],
        ["Doctor:", rx.doctor.display_name, "Department:", rx.doctor.department.name],
        ["Age / Gender:", f"{rx.patient.age if rx.patient.age is not None else '-'} yrs / {rx.patient.gender or '-'}", "Blood Group:", rx.patient.blood_group or "-"],
        ["Rx Date:", rx.created_at.strftime("%d %b %Y"), "Follow-up:", rx.follow_up_date.strftime("%d %b %Y") if rx.follow_up_date else "As advised"],
    ]
    info_tbl = Table(info_data, colWidths=[28 * mm, 62 * mm, 28 * mm, 62 * mm])
    info_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), BRAND_LIGHT),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(info_tbl)
    story.append(Spacer(1, 8))

    if rx.vital_signs:
        story.append(Paragraph(f"<b>Vital Signs:</b> {rx.vital_signs}", st["normal"]))
    if rx.symptoms:
        story.append(Paragraph(f"<b>Symptoms:</b> {rx.symptoms}", st["normal"]))
    story.append(Paragraph(f"<b>Diagnosis:</b> {rx.diagnosis}", st["normal"]))

    story.append(Paragraph("Rx Medications", st["section"]))
    med_rows = [["#", "Medicine", "Dosage", "Frequency", "Duration", "Instructions"]]
    for idx, item in enumerate(rx.items, start=1):
        med_rows.append(
            [
                str(idx),
                item.medicine_name,
                item.dosage,
                item.frequency,
                item.duration,
                item.instructions or "-",
            ]
        )
    med_tbl = Table(med_rows, colWidths=[9 * mm, 46 * mm, 25 * mm, 32 * mm, 23 * mm, 45 * mm])
    med_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), BRAND_NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(med_tbl)

    if rx.advice:
        story.append(Paragraph("Medical Advice & Diet", st["section"]))
        story.append(Paragraph(rx.advice, st["normal"]))

    story.append(Spacer(1, 24))
    sig_tbl = Table(
        [
            ["", f"{rx.doctor.display_name}"],
            ["", f"{rx.doctor.qualification}"],
            ["Fictional demo document — CarePulse HMS", "Authorized Signature"],
        ],
        colWidths=[115 * mm, 65 * mm],
    )
    sig_tbl.setStyle(
        TableStyle(
            [
                ("ALIGN", (1, 0), (1, -1), "CENTER"),
                ("FONTNAME", (1, 0), (1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("TEXTCOLOR", (0, 2), (0, 2), MUTED_TEXT),
                ("LINEABOVE", (1, 0), (1, 0), 0.8, BRAND_NAVY),
                ("TOPPADDING", (1, 0), (1, 0), 4),
            ]
        )
    )
    story.append(sig_tbl)

    doc.build(story)
    return buf.getvalue()


def build_invoice_pdf(inv, config) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm)
    st = _styles()
    sym = config.get("HOSPITAL_CURRENCY", "₹")
    story = [_header_block(config, "TAX INVOICE", inv.invoice_number), Spacer(1, 10)]

    info_data = [
        ["Billed To:", inv.patient.user.full_name, "Issue Date:", inv.issue_date.strftime("%d %b %Y")],
        ["Patient ID:", inv.patient.patient_code, "Due Date:", inv.due_date.strftime("%d %b %Y") if inv.due_date else "On Receipt"],
        ["Phone:", inv.patient.user.phone or inv.patient.user.email, "Status:", inv.status.replace("_", " ").upper()],
    ]
    info_tbl = Table(info_data, colWidths=[26 * mm, 64 * mm, 26 * mm, 64 * mm])
    info_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), BRAND_LIGHT),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(info_tbl)
    story.append(Spacer(1, 10))

    item_rows = [["#", "Description", "Qty", "Unit Price", "Line Total"]]
    for idx, item in enumerate(inv.items, start=1):
        item_rows.append(
            [
                str(idx),
                item.description,
                str(item.quantity),
                _pdf_currency(item.unit_price, sym),
                _pdf_currency(item.line_total, sym),
            ]
        )
    item_tbl = Table(item_rows, colWidths=[10 * mm, 96 * mm, 16 * mm, 29 * mm, 29 * mm])
    item_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), BRAND_NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(item_tbl)
    story.append(Spacer(1, 10))

    totals = [
        ["Subtotal", _pdf_currency(inv.subtotal, sym)],
        ["Discount", f"-{_pdf_currency(inv.discount, sym)}"],
        [f"Tax ({inv.tax_rate}%)", _pdf_currency(inv.tax_amount, sym)],
        ["Total Amount", _pdf_currency(inv.total_amount, sym)],
        ["Amount Paid", _pdf_currency(inv.amount_paid, sym)],
        ["Balance Due", _pdf_currency(inv.balance_due, sym)],
    ]
    tot_tbl = Table([["" , r[0], r[1]] for r in totals], colWidths=[105 * mm, 42 * mm, 33 * mm])
    tot_tbl.setStyle(
        TableStyle(
            [
                ("ALIGN", (1, 0), (2, -1), "RIGHT"),
                ("FONTSIZE", (1, 0), (2, -1), 9.5),
                ("FONTNAME", (1, 3), (2, 3), "Helvetica-Bold"),
                ("FONTNAME", (1, 5), (2, 5), "Helvetica-Bold"),
                ("LINEABOVE", (1, 3), (2, 3), 1, BRAND_NAVY),
                ("BACKGROUND", (1, 5), (2, 5), BRAND_LIGHT),
                ("PADDING", (1, 0), (2, -1), 4),
            ]
        )
    )
    story.append(tot_tbl)

    if inv.payments:
        story.append(Paragraph("Payment History", st["section"]))
        pay_rows = [["Date", "Method", "Reference", "Amount"]]
        for p in inv.payments:
            pay_rows.append(
                [
                    p.paid_at.strftime("%d %b %Y %H:%M"),
                    p.payment_method,
                    p.reference_number or "-",
                    _pdf_currency(p.amount, sym),
                ]
            )
        pay_tbl = Table(pay_rows, colWidths=[45 * mm, 40 * mm, 55 * mm, 40 * mm])
        pay_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), BRAND_BLUE),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("ALIGN", (3, 0), (3, -1), "RIGHT"),
                    ("GRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(pay_tbl)

    if inv.notes:
        story.append(Spacer(1, 10))
        story.append(Paragraph(f"<b>Notes:</b> {inv.notes}", st["small"]))

    doc.build(story)
    return buf.getvalue()


def build_report_pdf(title: str, subtitle: str, headers: list[str], rows: list[list], config) -> bytes:
    buf = io.BytesIO()
    use_landscape = len(headers) > 6
    page = landscape(A4) if use_landscape else A4
    doc = SimpleDocTemplate(buf, pagesize=page, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    st = _styles()

    story = [
        Paragraph(f"{config.get('HOSPITAL_NAME', 'CarePulse Multispecialty Hospital')} — {title}", st["title"]),
        Paragraph(subtitle, st["subtitle"]),
    ]

    data = [headers] + [[str(c) if c is not None else "-" for c in row] for row in rows]
    avail_w = (page[0] - 24 * mm)
    col_w = [avail_w / max(1, len(headers))] * len(headers)
    tbl = Table(data, colWidths=col_w, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), BRAND_NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.8 if use_landscape else 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, BORDER_COLOR),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(tbl)
    doc.build(story)
    return buf.getvalue()
