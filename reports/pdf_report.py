"""PDF export (reportlab). Mirrors the HTML reports in a simpler layout."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

import io

from branding import APP_NAME, logo_png_bytes
from config import reports_dir, resolve_data_path
from storage.db import Database

_S = getSampleStyleSheet()
_STATUS_COLORS = {"PASS": "#16a34a", "FAIL": "#dc2626", "BLOCKED": "#d97706", "ERROR": "#7c3aed"}


def _p(text, style="BodyText") -> Paragraph:
    return Paragraph(escape(str(text if text is not None else "")).replace("\n", "<br/>"), _S[style])


def _kv_table(rows: list[tuple[str, object]]) -> Table:
    table = Table([[_p(k, "Heading6"), _p(v)] for k, v in rows], colWidths=[38 * mm, 135 * mm])
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef2f7"))]))
    return table


def _image(rel: str):
    path = resolve_data_path(rel) if rel else None
    if not path or not path.exists():
        return None
    from PIL import Image as PILImage  # installed with reportlab's dependency pillow
    with PILImage.open(path) as im:
        w, h = im.size
    width = 170 * mm
    return Image(str(path), width=width, height=min(width * h / w, 200 * mm))


def _brand_header() -> list:
    data = logo_png_bytes(128)
    cell = [Image(io.BytesIO(data), width=12 * mm, height=12 * mm)] if data else []
    table = Table([cell + [Paragraph(f"<b>{APP_NAME}</b> - AI-powered ISTQB test automation", _S["BodyText"])]],
                  colWidths=[15 * mm, 150 * mm] if cell else [165 * mm])
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return [table, Spacer(1, 4 * mm)]


def run_report_pdf(db: Database, run_id: str, out_path: Path | None = None) -> Path:
    run = db.get_run(run_id)
    if run is None:
        raise ValueError(f"Unknown run {run_id}")
    results = db.get_results(run_id)
    out_path = out_path or reports_dir() / f"run_{run_id}_{datetime.now():%Y%m%d_%H%M%S}.pdf"
    story = _brand_header() + [_p("Test Execution Report", "Title"),
             _kv_table([("Project", run["project_name"]), ("Website URL", run["website_url"]),
                        ("Execution date", f'{run["started_at"]} to {run["finished_at"]}'),
                        ("Duration", f'{run["duration_s"]} s'), ("Browser", run["browser"]),
                        ("Environment", "; ".join(f"{k}: {v}" for k, v in run["environment"].items() if k != "user_agent")),
                        ("Totals", f'{run["total"]} total / {run["passed"]} passed / {run["failed"]} failed / '
                                   f'{run["blocked"]} blocked / {run["errors"]} errors')]), Spacer(1, 8 * mm), _p("Results", "Heading2")]
    rows = [[_p("ID", "Heading6"), _p("Status", "Heading6"), _p("Duration", "Heading6"), _p("Failed step / reason", "Heading6")]]
    for r in results:
        rows.append([_p(r["tc_id"]), _p(r["status"]), _p(f'{r["duration_s"]}s'), _p(r["failed_step"] or r["blocked_reason"])])
    table = Table(rows, colWidths=[22 * mm, 22 * mm, 22 * mm, 107 * mm], repeatRows=1)
    style = [("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey), ("VALIGN", (0, 0), (-1, -1), "TOP")]
    for i, r in enumerate(results, 1):
        style.append(("TEXTCOLOR", (1, i), (1, i), colors.HexColor(_STATUS_COLORS[r["status"]])))
    table.setStyle(TableStyle(style))
    story.append(table)
    for r in results:
        if r["status"] == "PASS":
            continue
        story += [Spacer(1, 6 * mm), _p(f'{r["tc_id"]} - {r["status"]}', "Heading3")]
        if r["status"] == "BLOCKED":
            story.append(_kv_table([("Blocked because", r["blocked_reason"])]))
        else:
            story.append(_kv_table([("Failed step", f'#{r["failed_step_index"]} {r["failed_step"]}'), ("Expected", r["expected"]),
                                    ("Actual", r["actual"]), ("Error", r["error"]), ("URL", r["url"])]))
            img = _image(r["screenshot"])
            if img:
                story += [Spacer(1, 3 * mm), img]
    SimpleDocTemplate(str(out_path), pagesize=A4, title=f"Execution report {run_id}",
                      leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm, bottomMargin=15 * mm).build(story)
    return out_path


def bug_report_pdf(db: Database, bug: dict, out_path: Path | None = None) -> Path:
    ev, ref = bug.get("evidence") or {}, bug.get("reference") or {}
    out_path = out_path or reports_dir() / f"bug_{bug['bug_id']}_{datetime.now():%Y%m%d_%H%M%S}.pdf"
    steps = "\n".join(re.sub(r"^\d+\.\s*", f"{i}. ", s) if re.match(r"^\d+\.", s) else s
                      for i, s in enumerate(bug.get("steps_to_reproduce", []), 1))
    story = _brand_header() + [_p(f'Bug Report {bug["bug_id"]}', "Title"), _kv_table([
        ("Bug_ID", bug["bug_id"]), ("Title", bug["title"]), ("Description", bug["description"]), ("Module", bug["module"]),
        ("Version", bug["version"]), ("Preconditions", bug["preconditions"]), ("Steps to reproduce", steps),
        ("Expected result", bug["expected_result"]), ("Actual result", bug["actual_result"]), ("Impact", bug["impact"]),
        ("Errors", "\n".join(ev.get("errors", []))), ("URL", ", ".join(ev.get("urls", []))),
        ("Reference", "\n".join(f"{k}: {v}" for k, v in ref.items() if v)), ("Reporter", bug["reporter"]),
        ("Status", bug["status"] + (f' (duplicate of {bug["duplicate_of"]})' if bug.get("duplicate_of") else "")),
        ("Assigned developer", bug["assigned_to"]), ("Fixed by", bug["fixed_by"]), ("Date opened", bug["date_opened"]),
        ("Date closed", bug["date_closed"]), ("Severity", bug["severity"])])]
    for rel in ev.get("screenshots", []):
        img = _image(rel)
        if img:
            story += [Spacer(1, 4 * mm), _p("Screenshot", "Heading4"), img]
    SimpleDocTemplate(str(out_path), pagesize=A4, title=f"Bug report {bug['bug_id']}",
                      leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm, bottomMargin=15 * mm).build(story)
    return out_path


def register_pdf(db: Database, report_type: str, ref_id: str, path: Path) -> None:
    db.add_report(report_type, ref_id, "pdf", path.relative_to(reports_dir().parent).as_posix())
