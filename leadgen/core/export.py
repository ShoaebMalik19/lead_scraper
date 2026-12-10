"""Generic Excel/CSV writers. Each scraper decides its own sheets and columns."""
import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

TIER_FILL = {"A": "C6EFCE", "B": "FFEB9C", "C": "F2F2F2"}


def save_xlsx(path: Path, sheets: list[tuple[str, list[str], list[dict]]]) -> Path:
    """sheets: [(title, headers, rows)]. Rows with a 'tier' column get colour-coded."""
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    for i, (title, headers, rows) in enumerate(sheets):
        ws = wb.active if i == 0 else wb.create_sheet()
        ws.title = title[:31]
        ws.append(headers)
        tier_col = headers.index("tier") + 1 if "tier" in headers else None
        for r in rows:
            ws.append([r.get(h) for h in headers])
            if tier_col and r.get("tier") in TIER_FILL:
                ws.cell(ws.max_row, tier_col).fill = PatternFill("solid", fgColor=TIER_FILL[r["tier"]])
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F3A5F")
            cell.alignment = Alignment(vertical="center")
        ws.freeze_panes = "A2"
        if rows:
            ws.auto_filter.ref = ws.dimensions
        for j, h in enumerate(headers, 1):
            width = max([len(h)] + [len(str(r.get(h) or "")) for r in rows[:300]])
            ws.column_dimensions[get_column_letter(j)].width = min(max(width + 2, 8), 60)
    wb.save(path)
    return path


def save_csv(path: Path, headers: list[str], rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=headers, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path
