"""Excel (openpyxl) and PDF (reportlab) export of tabular reports."""

import io
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ACCENT = "1D4ED8"


def _fmt(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        return v.strftime("%d/%m/%Y %H:%M")
    if isinstance(v, date):
        return v.strftime("%d/%m/%Y")
    if isinstance(v, bool):
        return "Ya" if v else "Tidak"
    return "" if v is None else v


def to_xlsx(report: dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = report["title"][:31]
    ws.append([report["title"]])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([report.get("subtitle", "")])
    ws.append([f"Dibuat: {datetime.now():%d/%m/%Y %H:%M} oleh {report.get('generated_by', '-')}"])
    ws.append([])
    cols = report["columns"]
    ws.append([c["label"] for c in cols])
    header_row = ws.max_row
    for i in range(1, len(cols) + 1):
        cell = ws.cell(row=header_row, column=i)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=ACCENT)
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for row in report["rows"]:
        ws.append([_fmt(row.get(c["key"])) for c in cols])
    for i, c in enumerate(cols, start=1):
        width = max([len(str(c["label"]))] + [len(str(_fmt(r.get(c["key"])))) for r in report["rows"][:500]])
        ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), 60)
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    if report.get("summary"):
        ws.append([])
        for k, v in report["summary"].items():
            ws.append([k, _fmt(v)])
            ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_pdf(report: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm, title=report["title"])
    styles = getSampleStyleSheet()
    cell = styles["BodyText"].clone("cell", fontSize=7.5, leading=9)
    head = styles["BodyText"].clone("head", fontSize=7.5, leading=9, textColor=colors.white, fontName="Helvetica-Bold")
    story: list[Any] = [Paragraph(report["title"], styles["Title"])]
    if report.get("subtitle"):
        story.append(Paragraph(report["subtitle"], styles["Normal"]))
    story.append(Paragraph(f"Dibuat: {datetime.now():%d/%m/%Y %H:%M} oleh {report.get('generated_by', '-')}",
                           styles["Normal"]))
    story.append(Spacer(1, 6 * mm))
    cols = report["columns"]
    data = [[Paragraph(str(c["label"]), head) for c in cols]]
    for r in report["rows"]:
        data.append([Paragraph(str(_fmt(r.get(c["key"]))), cell) for c in cols])
    if len(data) == 1:
        data.append([Paragraph("Tidak ada data", cell)] + [""] * (len(cols) - 1))
    width = doc.width / len(cols)
    t = Table(data, colWidths=[width] * len(cols), repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(f"#{ACCENT}")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(t)
    if report.get("summary"):
        story.append(Spacer(1, 5 * mm))
        for k, v in report["summary"].items():
            story.append(Paragraph(f"<b>{k}:</b> {_fmt(v)}", styles["Normal"]))
    doc.build(story)
    return buf.getvalue()
