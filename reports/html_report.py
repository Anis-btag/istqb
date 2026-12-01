"""Self-contained HTML reports (screenshots are embedded, so the file can be moved/emailed)."""
from __future__ import annotations

import base64
import html
import re
from datetime import datetime
from pathlib import Path

from branding import ACCENT, APP_NAME, logo_data_uri
from config import reports_dir, resolve_data_path
from storage.db import Database

CSS = """
body{font-family:Segoe UI,Arial,sans-serif;margin:0;background:#f4f6f8;color:#1f2937}
.wrap{max-width:1050px;margin:0 auto;padding:24px}
h1{margin:0 0 4px}h2{margin-top:32px;border-bottom:2px solid #BC3F05;padding-bottom:4px}
.brand{display:flex;align-items:center;gap:12px;margin-bottom:18px;padding-bottom:12px;border-bottom:1px solid #e5e7eb}
.brand img{width:44px;height:44px;border-radius:10px}.brand b{font-size:20px;color:#BC3F05}.brand span{display:block;font-size:12px;color:#6b7280}
.card{background:#fff;border-radius:8px;padding:16px 20px;margin:12px 0;box-shadow:0 1px 3px rgba(0,0,0,.1)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:12px}
.stat{text-align:center;padding:12px;border-radius:8px;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.1)}
.stat b{display:block;font-size:28px}
table{border-collapse:collapse;width:100%;background:#fff}th,td{border:1px solid #e5e7eb;padding:6px 10px;text-align:left;vertical-align:top;font-size:14px}
th{background:#fdeee6;width:1%;white-space:nowrap}
.badge{padding:2px 10px;border-radius:12px;color:#fff;font-weight:600;font-size:13px}
.PASS{background:#16a34a}.FAIL{background:#dc2626}.BLOCKED{background:#d97706}.ERROR{background:#7c3aed}
.sev-Critical{background:#991b1b}.sev-Major{background:#dc2626}.sev-Minor{background:#d97706}.sev-Low{background:#2563eb}
.st{background:#475569}
img.shot{max-width:100%;border:1px solid #d1d5db;border-radius:4px;margin-top:6px}
.small{color:#6b7280;font-size:13px}pre{white-space:pre-wrap;background:#f3f4f6;padding:8px;border-radius:4px;font-size:13px}
@media print{body{background:#fff}.card,.stat{box-shadow:none;border:1px solid #ddd}}
"""


def esc(value) -> str:
    return html.escape("" if value is None else str(value))


def image_tag(rel_path: str, embed: bool = True) -> str:
    if not rel_path:
        return ""
    path = resolve_data_path(rel_path)
    if not path.exists():
        return f'<p class="small">Screenshot missing: {esc(rel_path)}</p>'
    if embed:
        data = base64.b64encode(path.read_bytes()).decode()
        return f'<img class="shot" alt="screenshot {esc(path.name)}" src="data:image/png;base64,{data}">'
    return f'<img class="shot" alt="screenshot" src="{esc(path.as_uri())}">'


def _brand() -> str:
    logo = logo_data_uri(96)
    img = f'<img src="{logo}" alt="{APP_NAME}">' if logo else ""
    return f'<div class="brand">{img}<div><b>{APP_NAME}</b><span>AI-powered ISTQB test automation</span></div></div>'


def _page(title: str, body: str) -> str:
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{esc(title)}</title>'
            f'<style>{CSS}</style></head><body><div class="wrap">{_brand()}{body}'
            f'<p class="small">Generated {datetime.now():%Y-%m-%d %H:%M:%S}</p></div></body></html>')


def _badge(status: str, cls: str | None = None) -> str:
    return f'<span class="badge {cls or status}">{esc(status)}</span>'


def render_run_report(db: Database, run_id: str, embed_images: bool = True) -> str:
    run = db.get_run(run_id)
    if run is None:
        raise ValueError(f"Unknown run {run_id}")
    results = db.get_results(run_id)
    env = run["environment"]
    env_rows = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in env.items() if k != "browser")
    stats = "".join(f'<div class="stat"><b>{n}</b>{label}</div>' for label, n in (
        ("Total", run["total"]), ("Passed", run["passed"]), ("Failed", run["failed"]),
        ("Blocked", run["blocked"]), ("Errors", run["errors"])))
    rows = ""
    for r in results:
        tc = db.get_test_case(r["tc_id"])
        objective = tc["data"]["objective"] if tc else ""
        rows += (f'<tr><td>{esc(r["tc_id"])}</td><td>{esc(objective)}</td><td>{_badge(r["status"])}</td>'
                 f'<td>{r["duration_s"]}s</td><td>{esc(r["failed_step"] or r["blocked_reason"])}</td></tr>')
    details = ""
    for r in results:
        if r["status"] == "PASS":
            continue
        shot = image_tag(r["screenshot"], embed_images)
        reason = (f'<tr><th>Blocked because</th><td>{esc(r["blocked_reason"])}</td></tr>' if r["status"] == "BLOCKED" else
                  f'<tr><th>Failed step</th><td>#{esc(r["failed_step_index"])} {esc(r["failed_step"])}</td></tr>'
                  f'<tr><th>Expected</th><td>{esc(r["expected"])}</td></tr><tr><th>Actual</th><td>{esc(r["actual"])}</td></tr>'
                  f'<tr><th>Error</th><td>{esc(r["error"])}</td></tr><tr><th>URL</th><td>{esc(r["url"])}</td></tr>')
        console = f'<tr><th>Console / network</th><td><pre>{esc(chr(10).join(r["console_log"]))}</pre></td></tr>' if r["console_log"] else ""
        details += f'<div class="card"><h3>{esc(r["tc_id"])} {_badge(r["status"])}</h3><table>{reason}{console}</table>{shot}</div>'
    body = (f'<h1>Test Execution Report</h1><p class="small">{esc(run["project_name"])} &middot; {esc(run["run_id"])}</p>'
            f'<div class="card"><table><tr><th>Project</th><td>{esc(run["project_name"])}</td></tr>'
            f'<tr><th>Website URL</th><td>{esc(run["website_url"])}</td></tr>'
            f'<tr><th>Execution date</th><td>{esc(run["started_at"])} &rarr; {esc(run["finished_at"])}</td></tr>'
            f'<tr><th>Duration</th><td>{esc(run["duration_s"])} s</td></tr>'
            f'<tr><th>Browser</th><td>{esc(run["browser"])}</td></tr>{env_rows}</table></div>'
            f'<div class="grid">{stats}</div><h2>Results</h2>'
            f'<table><tr><th>ID</th><th>Objective</th><th>Status</th><th>Duration</th><th>Failed step / reason</th></tr>{rows}</table>'
            f'<h2>Failures, errors and blocked tests</h2>{details or "<p>None. All executed tests passed.</p>"}')
    return _page(f"Execution report {run_id}", body)


def render_bug_report(bug: dict, embed_images: bool = True) -> str:
    ev, ref = bug.get("evidence") or {}, bug.get("reference") or {}
    strip_no = lambda step: re.sub(r"^\d+\.\s*", "", step)
    steps = "".join("<li>" + esc(strip_no(s)) + "</li>" for s in bug.get("steps_to_reproduce", []))
    shots = "".join(image_tag(p, embed_images) for p in ev.get("screenshots", []))
    errors = "<br>".join(esc(e) for e in ev.get("errors", []))
    env = ", ".join(f"{k}: {v}" for k, v in (ev.get("environment") or {}).items() if k != "user_agent")
    occurrences = ", ".join(f'{o["tc_id"]} ({o["run_id"]})' for o in ev.get("occurrences", []))
    reference = "<br>".join(f"{esc(k)}: {esc(v)}" for k, v in ref.items() if v)
    rows = [("Bug_ID", esc(bug["bug_id"])), ("Title", esc(bug["title"])), ("Description", esc(bug["description"])),
            ("Module", esc(bug["module"])), ("Version", esc(bug["version"])), ("Preconditions", esc(bug["preconditions"])),
            ("Steps to reproduce", f"<ol>{steps}</ol>"), ("Expected result", esc(bug["expected_result"])),
            ("Actual result", esc(bug["actual_result"])), ("Impact", esc(bug["impact"])),
            ("Evidence", f"{shots}<p><b>Errors:</b><br>{errors}</p><p class='small'>URL: {esc(', '.join(ev.get('urls', [])))}<br>Environment: {esc(env)}<br>Occurrences: {esc(occurrences)}</p>"),
            ("Reference", reference), ("Reporter", esc(bug["reporter"])),
            ("Status", _badge(bug["status"], "st") + (f' (duplicate of {esc(bug["duplicate_of"])})' if bug.get("duplicate_of") else "")),
            ("Assigned developer", esc(bug["assigned_to"])), ("Fixed by", esc(bug["fixed_by"])),
            ("Date opened", esc(bug["date_opened"])), ("Date closed", esc(bug["date_closed"])),
            ("Severity", _badge(bug["severity"], f"sev-{bug['severity']}"))]
    table = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in rows)
    return _page(f"Bug report {bug['bug_id']}", f"<h1>Bug Report {esc(bug['bug_id'])}</h1><div class='card'><table>{table}</table></div>")


def render_bug_list(bugs: list[dict]) -> str:
    rows = "".join(f'<tr><td>{esc(b["bug_id"])}</td><td>{esc(b["title"])}</td><td>{esc(b["module"])}</td>'
                   f'<td>{_badge(b["severity"], "sev-" + b["severity"])}</td><td>{esc(b["status"])}</td>'
                   f'<td>{esc(b["assigned_to"])}</td><td>{esc(b["date_opened"])}</td></tr>' for b in bugs)
    body = (f"<h1>Bug List ({len(bugs)})</h1><table><tr><th>ID</th><th>Title</th><th>Module</th><th>Severity</th>"
            f"<th>Status</th><th>Assigned</th><th>Opened</th></tr>{rows}</table>")
    return _page("Bug list", body)


def save_html(db: Database, report_type: str, ref_id: str, html_text: str) -> Path:
    path = reports_dir() / f"{report_type}_{ref_id}_{datetime.now():%Y%m%d_%H%M%S}.html"
    path.write_text(html_text, encoding="utf-8")
    db.add_report(report_type, ref_id, "html", path.relative_to(reports_dir().parent).as_posix())
    return path
