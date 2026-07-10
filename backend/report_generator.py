"""
Generates human-readable Risk Assessment Reports in PDF and DOCX formats.
"""
import json
import os
import datetime
from backend.config import REPORT_DIR
from backend import models


def _safe_list(value):
    if not value:
        return []
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else [str(parsed)]
    except (json.JSONDecodeError, TypeError):
        return [value]


def generate_docx_report(document: "models.Document", analysis: "models.Analysis") -> str:
    from docx import Document as DocxDocument
    from docx.shared import Pt, RGBColor

    doc = DocxDocument()
    doc.add_heading("AI Contract Risk Assessment Report", level=0)
    doc.add_paragraph(f"Document: {document.original_filename}")
    doc.add_paragraph(f"Generated: {datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
    doc.add_paragraph(f"Overall Risk Score: {analysis.risk_score:.0f} / 100")

    doc.add_heading("Executive Summary", level=1)
    doc.add_paragraph(analysis.executive_summary or "N/A")

    doc.add_heading("Contract Details", level=1)
    table_data = [
        ("Contract Type", analysis.contract_type),
        ("Parties", ", ".join(_safe_list(analysis.parties))),
        ("Effective Date", analysis.effective_date),
        ("Expiry Date", analysis.expiry_date),
        ("Payment Terms", analysis.payment_terms),
        ("Renewal Clause", analysis.renewal_clause),
        ("Confidentiality Clause", analysis.confidentiality_clause),
        ("Termination Clause", analysis.termination_clause),
        ("Responsibilities", analysis.responsibilities),
    ]
    table = doc.add_table(rows=0, cols=2)
    table.style = "Light Grid Accent 1"
    for label, value in table_data:
        row = table.add_row().cells
        row[0].text = label
        row[1].text = value or "Not specified"

    doc.add_heading("Key Obligations", level=1)
    for item in _safe_list(analysis.key_obligations):
        doc.add_paragraph(item, style="List Bullet")

    doc.add_heading("Important Dates", level=1)
    for item in _safe_list(analysis.important_dates):
        doc.add_paragraph(item, style="List Bullet")

    doc.add_heading("Detected Risks & Clause Analysis", level=1)
    for risk in analysis.risks:
        p = doc.add_paragraph()
        run = p.add_run(f"[{risk.severity.upper()}] {risk.title} (confidence: {risk.confidence_score:.0%})")
        run.bold = True
        if risk.severity == "high":
            run.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
        doc.add_paragraph(f"Issue: {risk.description}")
        doc.add_paragraph(f"Why flagged: {risk.explanation}")
        doc.add_paragraph("")

    doc.add_heading("Recommended Actions", level=1)
    for item in _safe_list(analysis.recommended_actions):
        doc.add_paragraph(item, style="List Bullet")

    out_path = os.path.join(REPORT_DIR, f"report_doc{document.id}.docx")
    doc.save(out_path)
    return out_path


def generate_pdf_report(document: "models.Document", analysis: "models.Analysis") -> str:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, ListFlowable, ListItem

    out_path = os.path.join(REPORT_DIR, f"report_doc{document.id}.pdf")
    doc = SimpleDocTemplate(out_path, pagesize=A4, topMargin=2 * cm, bottomMargin=2 * cm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleX", parent=styles["Title"], textColor=colors.HexColor("#1a5632"))
    h_style = ParagraphStyle("H", parent=styles["Heading2"], spaceBefore=14)
    body = styles["BodyText"]

    story = [
        Paragraph("AI Contract Risk Assessment Report", title_style),
        Spacer(1, 8),
        Paragraph(f"<b>Document:</b> {document.original_filename}", body),
        Paragraph(f"<b>Generated:</b> {datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}", body),
        Paragraph(f"<b>Overall Risk Score:</b> {analysis.risk_score:.0f} / 100", body),

        Paragraph("Executive Summary", h_style),
        Paragraph(analysis.executive_summary or "N/A", body),

        Paragraph("Contract Details", h_style),
    ]

    details = [
        ("Contract Type", analysis.contract_type),
        ("Parties", ", ".join(_safe_list(analysis.parties))),
        ("Effective Date", analysis.effective_date),
        ("Expiry Date", analysis.expiry_date),
        ("Payment Terms", analysis.payment_terms),
        ("Renewal Clause", analysis.renewal_clause),
        ("Confidentiality Clause", analysis.confidentiality_clause),
        ("Termination Clause", analysis.termination_clause),
    ]
    for label, value in details:
        story.append(Paragraph(f"<b>{label}:</b> {value or 'Not specified'}", body))

    story.append(Paragraph("Key Obligations", h_style))
    obligations = _safe_list(analysis.key_obligations)
    if obligations:
        story.append(ListFlowable([ListItem(Paragraph(o, body)) for o in obligations], bulletType="bullet"))

    story.append(Paragraph("Detected Risks & Clause Analysis", h_style))
    for risk in analysis.risks:
        color = {"high": "#c00000", "medium": "#b8860b", "low": "#2e7d32"}.get(risk.severity, "#000000")
        story.append(Paragraph(
            f'<font color="{color}"><b>[{risk.severity.upper()}] {risk.title}</b></font> '
            f'(confidence: {risk.confidence_score:.0%})', body))
        story.append(Paragraph(f"Issue: {risk.description}", body))
        story.append(Paragraph(f"Why flagged: {risk.explanation}", body))
        story.append(Spacer(1, 6))

    story.append(Paragraph("Recommended Actions", h_style))
    actions = _safe_list(analysis.recommended_actions)
    if actions:
        story.append(ListFlowable([ListItem(Paragraph(a, body)) for a in actions], bulletType="bullet"))

    doc.build(story)
    return out_path
