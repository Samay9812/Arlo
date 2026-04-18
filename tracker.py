import openpyxl
import os
from datetime import datetime

TRACKER_FILE = "applications.xlsx"
COLUMNS = [
    "Date Applied", "Company", "Role", "Match Score (%)",
    "Resume Bullets", "About Company", "Why Hire You", "JD Summary"
]


def init_tracker():
    if not os.path.exists(TRACKER_FILE):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Applications"
        ws.append(COLUMNS)
        from openpyxl.styles import Font, PatternFill, Alignment
        header_fill = PatternFill(start_color="1B2B4B", end_color="1B2B4B", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", wrap_text=True)
        col_widths = [14, 20, 30, 14, 60, 50, 50, 60]
        for i, width in enumerate(col_widths, 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = width
        wb.save(TRACKER_FILE)


def save_application(company, role, match_score, resume_bullets, about_company, why_hire_you, jd_text):
    init_tracker()
    wb = openpyxl.load_workbook(TRACKER_FILE)
    ws = wb.active
    from openpyxl.styles import Alignment
    row = [
        datetime.now().strftime("%d %b %Y"),
        company.strip(),
        role.strip(),
        match_score,
        resume_bullets[:2000] if resume_bullets else "",
        about_company[:1000] if about_company else "",
        why_hire_you[:1000] if why_hire_you else "",
        jd_text[:1000] if jd_text else ""
    ]
    ws.append(row)
    for cell in ws[ws.max_row]:
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(TRACKER_FILE)
    return True