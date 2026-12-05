"""Excel export (openpyxl)."""

from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


def to_excel(sheets):
    """sheets: {"Sheet name": list of dicts}  ->  .xlsx bytes"""
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(title=str(name)[:31])
        if not rows:
            ws.append(["No data"])
            continue
        headers = list(rows[0].keys())
        ws.append(headers)
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="14468C")
        for row in rows:
            ws.append([_cell(row.get(h)) for h in headers])
        for i, h in enumerate(headers, start=1):
            longest = max([len(str(h))] + [len(str(r.get(h, ""))) for r in rows[:200]])
            ws.column_dimensions[get_column_letter(i)].width = min(45, longest + 2)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return float(value)
    return value
