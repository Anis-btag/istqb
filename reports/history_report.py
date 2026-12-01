"""Project-level HTML report: trend over runs, regressions, flaky tests, traceability and bug statistics.

Complements reports/html_report.py (which reports ONE run or ONE bug). Same look and feel.
"""
from __future__ import annotations

from pathlib import Path

from reports.html_report import _badge, _page, esc, save_html
from storage import history
from storage.db import Database

_COVERAGE_CLASS = {"PASSING": "PASS", "FAILING": "FAIL", "PARTIAL": "BLOCKED", "NOT RUN": "st", "NOT COVERED": "st"}


def _bar(percent: float | None) -> str:
    if percent is None:
        return "n/a"
    return (f'<div style="background:#e5e7eb;border-radius:4px;min-width:110px">'
            f'<div style="width:{percent}%;background:#16a34a;height:10px;border-radius:4px"></div></div>'
            f'<span class="small">{percent}%</span>')


def _table(headers: list[str], rows: list[list[str]], empty: str) -> str:
    if not rows:
        return f"<p>{esc(empty)}</p>"
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table><tr>{head}</tr>{body}</table>"


def render_history_report(db: Database, last_n: int = 20) -> str:
    ov = history.overview(db)
    stats = "".join(f'<div class="stat"><b>{n}</b>{label}</div>' for label, n in (
        ("Requirements", ov["requirements"]), ("Test cases", ov["test_cases"]), ("Runs", ov["runs"]),
        ("Open bugs", ov["bugs"]["open"]), ("To review", ov["failures_to_review"])))

    runs = history.trend(db, last_n)
    trend_html = _table(
        ["Run", "Started", "Browser", "Suite", "Total", "Pass", "Fail", "Error", "Blocked", "Pass rate"],
        [[esc(r["run_id"]), esc(r["started_at"]), esc(r["browser"]), esc(r["suite"]), r["total"], r["passed"],
          r["failed"], r["errors"], r["blocked"], _bar(r["pass_rate"])] for r in reversed(runs)],
        "No run yet.")

    changes_html = "<p>At least two runs are needed to compare.</p>"
    if len(runs) >= 2:
        older, newer = runs[-2]["run_id"], runs[-1]["run_id"]
        diff = history.compare_runs(db, older, newer)
        pieces = []
        for key, label in (("regressions", "Regressions (PASS to FAIL/ERROR)"), ("fixed", "Fixed (FAIL/ERROR to PASS)"),
                           ("still_failing", "Still failing"), ("new", "New tests"), ("removed", "Removed tests")):
            ids = ", ".join(esc(i["tc_id"]) for i in diff[key]) or "none"
            pieces.append(f"<tr><th>{label}</th><td>{ids}</td></tr>")
        changes_html = f'<p class="small">{esc(older)} &rarr; {esc(newer)}</p><table>{"".join(pieces)}</table>'

    flaky = history.flaky_tests(db)
    flaky_html = _table(["Test", "Executions", "Passes", "Failures", "Flips", "Flip rate"],
                        [[esc(f["tc_id"]), f["executions"], f["passes"], f["failures"], f["flips"], f["flip_rate"]]
                         for f in flaky], "No flaky test detected.")

    slow_html = _table(["Test", "Executions", "Average (s)", "Maximum (s)"],
                       [[esc(s["tc_id"]), s["executions"], s["avg_duration_s"], s["max_duration_s"]]
                        for s in history.slowest_tests(db, 10)], "No execution data yet.")

    matrix = history.traceability_matrix(db)
    summary = history.traceability_summary(matrix)
    trace_html = _table(
        ["Requirement", "Criterion", "Description", "Test cases", "Coverage"],
        [[esc(m["requirement_id"]), esc(m["criterion_id"]), esc(m["criterion"]), esc(", ".join(m["test_cases"]) or "-"),
          _badge(m["coverage"], _COVERAGE_CLASS[m["coverage"]])] for m in matrix], "No requirements yet.")
    covered = summary["covered_percent"]

    bugs = ov["bugs"]
    bug_rows = [[esc(k), n] for k, n in sorted(bugs["by_status"].items())]
    sev_rows = [[esc(k), n] for k, n in sorted(bugs["by_severity"].items())]
    avg_close = bugs["avg_days_to_close"]
    bug_html = (f'<p>{bugs["total"]} bug(s), {bugs["open"]} open'
                f'{f", average time to close {avg_close} days" if avg_close is not None else ""}.</p>'
                f'<div class="grid"><div>{_table(["Status", "Count"], bug_rows, "No bugs.")}</div>'
                f'<div>{_table(["Severity", "Count"], sev_rows, "No bugs.")}</div></div>')

    body = (f'<h1>Project History Report</h1><div class="grid">{stats}</div>'
            f'<h2>Run history (last {last_n})</h2>{trend_html}'
            f'<h2>Changes between the last two runs</h2>{changes_html}'
            f'<h2>Flaky tests</h2>{flaky_html}'
            f'<h2>Slowest tests</h2>{slow_html}'
            f'<h2>Requirement traceability'
            f'{f" ({covered}% of criteria have a test case)" if covered is not None else ""}</h2>{trace_html}'
            f'<h2>Bugs</h2>{bug_html}')
    return _page("Project history report", body)


def save_history_report(db: Database, last_n: int = 20) -> Path:
    """Render, save under data/reports and register in the report history."""
    return save_html(db, "history", "overview", render_history_report(db, last_n))
