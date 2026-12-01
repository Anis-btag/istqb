"""Whole pipeline: requirements -> (mocked) LLM -> validation -> translation -> real browser -> failure
-> tester-confirmed bug -> HTML/PDF reports. Only the LLM is simulated."""
import json
from pathlib import Path

import pytest

from bugs import service as svc
from execution.models import ExecutableTest
from execution.profile import SiteProfile
from execution.runner import ExecutionRunner, RunConfig
from execution.translator import translate_test_case
from generator import generator as gen
from reports import html_report, pdf_report

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.usefixtures("browser_available")
def test_full_pipeline(monkeypatch, db, demo_url):
    feature = json.loads((ROOT / "requirements" / "requirements.json").read_text())[0]
    cases = json.loads((ROOT / "samples" / "sample_test_cases.json").read_text())
    # a deliberately wrong expectation so one test FAILS (the demo site is correct)
    cases[3]["expected_result"] = "The error message 'Epic sadface: Something else entirely' is displayed."
    monkeypatch.setattr(gen, "ask_llm", lambda system, prompt: json.dumps(cases))

    db.upsert_requirement(feature)
    result = gen.generate_with_report(feature)
    assert result.report.ok and set(result.report.coverage) == {c["id"] for c in feature["acceptance_criteria"]}
    db.save_test_cases(feature["id"], result.test_cases)

    profile = SiteProfile.load(ROOT / "samples" / "demo_profile.json")
    tests = []
    for row in db.list_test_cases():
        t = translate_test_case(row["data"], profile)
        db.set_executable(row["tc_id"], t.actions, t.status, t.notes)
        tests.append(ExecutableTest(row["tc_id"], row["data"]["objective"], row["data"]["expected_result"], t.actions, t.status, False, t.notes))
    blocked = ExecutableTest("TC-099", "manual only", "n/a", [], "BLOCKED", False, ["cannot translate"])
    run = ExecutionRunner(RunConfig(website_url=demo_url, timeout_ms=2500, screenshots="failures")).run(tests + [blocked])
    db.save_run(run.to_dict())

    statuses = {r.tc_id: r.status for r in run.results}
    assert statuses == {"TC-001": "PASS", "TC-002": "PASS", "TC-003": "PASS", "TC-004": "FAIL", "TC-005": "PASS", "TC-099": "BLOCKED"}

    failures = db.list_failures("pending")
    assert [f["tc_id"] for f in failures] == ["TC-004"] and failures[0]["screenshot"]
    f = failures[0]
    tc = db.get_test_case("TC-004")
    draft = svc.build_bug_draft(f, tc["data"], feature, db.get_run(run.run_id), {"tester": "QA", "app_version": "demo-1"})
    assert svc.find_duplicates(db, draft) == []
    bug_id = svc.confirm_new_bug(db, draft, f["id"])
    bug = db.get_bug(bug_id)
    assert bug["reference"]["acceptance_criterion"] == "AC-01-4" and bug["evidence"]["screenshots"]

    page = html_report.render_run_report(db, run.run_id)
    assert "TC-004" in page and "BLOCKED" in page and "data:image/png;base64" in page and "Something else entirely" in page
    assert pdf_report.run_report_pdf(db, run.run_id).read_bytes().startswith(b"%PDF")
    assert pdf_report.bug_report_pdf(db, bug).read_bytes().startswith(b"%PDF")
    assert "BUG-0001" in html_report.render_bug_report(bug)
