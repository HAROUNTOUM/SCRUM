"""Excel and PDF renderers for the administrative reports."""
from __future__ import annotations

import io
from xml.sax.saxutils import escape
from collections.abc import Sequence

from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(value):
    """Neutralise spreadsheet formula injection from user-controlled text (names, subjects)."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def xlsx_response(filename: str, title: str, headers: Sequence[str], rows: Sequence[Sequence]) -> HttpResponse:
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws.append(list(headers))
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append([_safe_cell(v) for v in row])
    for column in ws.columns:
        ws.column_dimensions[column[0].column_letter].width = min(40, max(len(str(c.value or "")) for c in column) + 2)
    buf = io.BytesIO()
    wb.save(buf)
    response = HttpResponse(buf.getvalue(), content_type=XLSX_TYPE)
    response["Content-Disposition"] = f'attachment; filename="{filename}.xlsx"'
    return response


PDF_SAFE = str.maketrans({"−": "-", "→": "->", "…": "...", "’": "'", "\u202f": " ", "\xa0": " "})


def _pdf_text(value) -> str:
    """The built-in PDF fonts only cover Latin-1-ish glyphs: map the few typographic ones we use."""
    return str(value).translate(PDF_SAFE)


def pdf_response(filename: str, title: str, headers: Sequence[str], rows: Sequence[Sequence], subtitle: str = "") -> HttpResponse:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), title=title, leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    data = [[_pdf_text(h) for h in headers]] + [[_pdf_text(v) for v in row] for row in rows]
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4a3a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1ede4")]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#bbb4a2")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story = [Paragraph(title, styles["Title"])]
    if subtitle:
        story.append(Paragraph(escape(_pdf_text(subtitle)), styles["Normal"]))  # escaped: filter values are user data
    doc.build(story + [Spacer(1, 10), table])
    response = HttpResponse(buf.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}.pdf"'
    return response
