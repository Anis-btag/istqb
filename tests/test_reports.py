import io

from PIL import Image

from bugs import service as svc
from config import resolve_data_path
from reports import html_report, pdf_report
from tests.test_storage_bugs import draft_for, seed_run


def make_png(rel="screenshots/a.png"):
    path = resolve_data_path(rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (400, 300), "red").save(path)


def seed_mixed(db):
    make_png()
    r = seed_run(db, actual="<script>alert(1)</script>")
    return r


def test_run_report_html_contents_and_escaping(db):
    seed_mixed(db)
    page = html_report.render_run_report(db, "RUN-1")
    for expected in ("Test Execution Report", "Proj", "http://site/", "chromium", "TC-001", "FAIL", "assert failed",
                     "data:image/png;base64,", "Failed step", "Products shown"):
        assert expected in page, expected
    assert "<script>alert(1)</script>" not in page and "&lt;script&gt;" in page
    assert "http://site/" in page and "<b>1</b>Total" in page


def test_run_report_with_blocked_and_all_counts(db):
    from execution.models import CaseResult, RunResult
    db.save_test_cases("US-01", [__import__("tests.conftest", fromlist=["make_tc"]).make_tc(1)])
    run = RunResult("RUN-9", "P", "http://s/", "t", "t", 3.0, "chromium", {}, {})
    run.results = [CaseResult("TC-001", "BLOCKED", blocked_reason="needs review"), CaseResult("TC-002", "PASS"), CaseResult("TC-003", "ERROR", error="boom")]
    db.save_run(run.to_dict())
    page = html_report.render_run_report(db, "RUN-9")
    assert "needs review" in page and "boom" in page and "BLOCKED" in page and "ERROR" in page
    row = db.get_run("RUN-9")
    assert (row["total"], row["passed"], row["failed"], row["blocked"], row["errors"]) == (3, 1, 0, 1, 1)


def test_saved_report_is_registered_openable_and_downloadable(db):
    seed_mixed(db)
    path = html_report.save_html(db, "run", "RUN-1", html_report.render_run_report(db, "RUN-1"))
    assert path.exists() and path.read_text(encoding="utf-8").startswith("<!doctype html>")
    entry = db.list_reports()[0]
    assert entry["fmt"] == "html" and (resolve_data_path(entry["path"])).read_bytes() == path.read_bytes()
    assert path.as_uri().startswith("file://")


def test_run_pdf_is_valid(db):
    seed_mixed(db)
    out = pdf_report.run_report_pdf(db, "RUN-1")
    data = out.read_bytes()
    assert data.startswith(b"%PDF") and len(data) > 2000
    pdf_report.register_pdf(db, "run", "RUN-1", out)
    assert db.list_reports()[0]["fmt"] == "pdf"


def test_bug_html_and_pdf_contain_every_required_field(db):
    make_png()
    r = seed_run(db)
    bug_id = svc.confirm_new_bug(db, draft_for(db, r), r["id"])
    svc.update_status(db, bug_id, "In Progress", assigned_to="Dev Bob")
    bug = db.get_bug(bug_id)
    page = html_report.render_bug_report(bug)
    for label in ("Bug_ID", "Title", "Description", "Module", "Version", "Preconditions", "Steps to reproduce", "Expected result",
                  "Actual result", "Impact", "Evidence", "Reference", "Reporter", "Status", "Assigned developer", "Fixed by",
                  "Date opened", "Date closed", "Severity"):
        assert f"<th>{label}</th>" in page, label
    assert "BUG-0001" in page and "Dev Bob" in page and "TC-001" in page and "AC-01-1" in page and "data:image/png" in page
    out = pdf_report.bug_report_pdf(db, bug)
    assert out.read_bytes().startswith(b"%PDF")
    assert "BUG-0001" in html_report.render_bug_list([bug])


def test_missing_screenshot_does_not_break_reports(db):
    seed_run(db)   # screenshot path points to a file that does not exist
    assert "Screenshot missing" in html_report.render_run_report(db, "RUN-1")
    assert pdf_report.run_report_pdf(db, "RUN-1").exists()
