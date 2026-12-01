"""Tests for storage/history.py, storage/maintenance.py and reports/history_report.py (no browser, no LLM)."""
import csv
import io
import json
import zipfile

import pytest

from config import get_data_dir
from execution.models import CaseResult, RunResult
from reports import history_report
from storage import history, maintenance
from storage.db import Database
from tests.conftest import FEATURE, make_tc


def add_run(db, run_id, started, outcomes, browser="chromium", suite=None, shots=False, duration=1.0):
    """Save a run. outcomes = {tc_id: status}. With shots=True every non-PASS result gets a real screenshot file."""
    run = RunResult(run_id, "Proj", "http://site/", started, started, 5.0, browser, {}, {"suite": suite} if suite else {})
    for tc_id, status in outcomes.items():
        rel = ""
        if shots and status in ("FAIL", "ERROR"):
            path = get_data_dir() / "screenshots" / run_id / f"{tc_id}.png"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"png")
            rel = f"screenshots/{run_id}/{tc_id}.png"
        run.results.append(CaseResult(tc_id=tc_id, status=status, duration_s=duration, started_at=started,
                                      failed_step_index=1 if status in ("FAIL", "ERROR") else None,
                                      failed_step="step" if status in ("FAIL", "ERROR") else "",
                                      expected="exp", actual="act", error="err" if status in ("FAIL", "ERROR") else "",
                                      url="http://site/", screenshot=rel,
                                      blocked_reason="not translated" if status == "BLOCKED" else ""))
    db.save_run(run.to_dict())


def seed_cases(db):
    db.upsert_requirement(FEATURE)
    db.save_test_cases("US-01", [make_tc(1), make_tc(2, "AC-01-2")])


# ------------------------------------------------------------------ history
def test_pass_rate_ignores_blocked_tests():
    assert history.pass_rate(3, 5, 1) == 75.0
    assert history.pass_rate(0, 1, 1) is None


def test_list_runs_filters_and_trend_order(db):
    add_run(db, "R1", "2026-01-01T10:00:00", {"TC-001": "PASS"}, browser="chromium")
    add_run(db, "R2", "2026-01-02T10:00:00", {"TC-001": "FAIL"}, browser="firefox", suite="cross_browser")
    add_run(db, "R3", "2026-01-03T10:00:00", {"TC-001": "PASS"}, browser="chromium", suite="responsive")
    assert [r["run_id"] for r in history.list_runs(db)] == ["R3", "R2", "R1"]
    assert [r["run_id"] for r in history.list_runs(db, browser="chromium")] == ["R3", "R1"]
    assert [r["run_id"] for r in history.list_runs(db, suite="cross_browser")] == ["R2"]
    assert [r["run_id"] for r in history.list_runs(db, suite="functional")] == ["R1"]  # default suite
    assert [r["run_id"] for r in history.list_runs(db, since="2026-01-02", until="2026-01-02")] == ["R2"]
    assert [r["run_id"] for r in history.trend(db, 2)] == ["R2", "R3"]  # oldest first, last N only


def test_compare_runs_classifies_every_test(db):
    add_run(db, "A", "2026-01-01T10:00:00", {"T1": "PASS", "T2": "FAIL", "T3": "FAIL", "T4": "PASS", "T5": "PASS", "T6": "PASS"})
    add_run(db, "B", "2026-01-02T10:00:00", {"T1": "FAIL", "T2": "PASS", "T3": "ERROR", "T4": "PASS", "T6": "BLOCKED", "T7": "PASS"})
    diff = history.compare_runs(db, "A", "B")
    ids = lambda key: [i["tc_id"] for i in diff[key]]
    assert ids("regressions") == ["T1"] and ids("fixed") == ["T2"] and ids("still_failing") == ["T3"]
    assert ids("new") == ["T7"] and ids("removed") == ["T5"] and ids("other_changes") == ["T6"]
    assert diff["unchanged"] == 1
    with pytest.raises(ValueError):
        history.compare_runs(db, "A", "NOPE")


def test_flaky_needs_two_flips_not_one(db):
    pattern = {"FLAKY": "PPFPF", "REGRESSED": "PPPFF", "STABLE": "PPPPP"}
    for i in range(5):
        add_run(db, f"R{i}", f"2026-01-0{i + 1}T10:00:00",
                {tc: ("PASS" if seq[i] == "P" else "FAIL") for tc, seq in pattern.items()})
    flaky = history.flaky_tests(db)
    assert [f["tc_id"] for f in flaky] == ["FLAKY"] and flaky[0]["flips"] == 3


def test_executions_and_slowest_tests(db):
    add_run(db, "R1", "2026-01-01T10:00:00", {"TC-001": "PASS", "TC-002": "BLOCKED"}, duration=2.0)
    add_run(db, "R2", "2026-01-02T10:00:00", {"TC-001": "FAIL"}, duration=4.0)
    assert [e["status"] for e in history.executions_of(db, "TC-001")] == ["PASS", "FAIL"]
    slow = history.slowest_tests(db)
    assert [s["tc_id"] for s in slow] == ["TC-001"] and slow[0]["avg_duration_s"] == 3.0  # BLOCKED not counted


def test_traceability_coverage_states(db):
    db.upsert_requirement({**FEATURE, "acceptance_criteria": FEATURE["acceptance_criteria"] + [{"id": "AC-01-3", "description": "x"}]})
    db.save_test_cases("US-01", [make_tc(1), make_tc(2, "AC-01-2")])
    states = lambda: {m["criterion_id"]: m["coverage"] for m in history.traceability_matrix(db)}
    assert states() == {"AC-01-1": "NOT RUN", "AC-01-2": "NOT RUN", "AC-01-3": "NOT COVERED"}
    add_run(db, "R1", "2026-01-01T10:00:00", {"TC-001": "PASS", "TC-002": "FAIL"})
    assert states() == {"AC-01-1": "PASSING", "AC-01-2": "FAILING", "AC-01-3": "NOT COVERED"}
    summary = history.traceability_summary(history.traceability_matrix(db))
    assert summary["covered_percent"] == 66.7 and summary["by_state"]["PASSING"] == 1


def test_bug_statistics(db):
    base = dict(steps_to_reproduce=[], evidence={}, reference={}, module="Login")
    db.insert_bug({**base, "title": "a", "status": "Open", "severity": "Major", "date_opened": "2026-01-01T00:00:00"})
    db.insert_bug({**base, "title": "b", "status": "Closed", "severity": "Low",
                   "date_opened": "2026-01-01T00:00:00", "date_closed": "2026-01-03T00:00:00"})
    stats = history.bug_statistics(db)
    assert stats["total"] == 2 and stats["open"] == 1 and stats["avg_days_to_close"] == 2.0
    assert stats["by_severity"] == {"Major": 1, "Low": 1}


# ------------------------------------------------------------------ delete / cleanup
def test_delete_run_keeps_bug_evidence_and_supports_dry_run(db):
    add_run(db, "R1", "2026-01-01T10:00:00", {"TC-001": "FAIL", "TC-002": "FAIL"}, shots=True)
    report = get_data_dir() / "reports" / "run_R1.html"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("<html></html>")
    db.add_report("run", "R1", "html", "reports/run_R1.html")
    db.insert_bug({"title": "bug", "status": "Open", "severity": "Major", "module": "Login", "steps_to_reproduce": [],
                   "reference": {}, "evidence": {"screenshots": ["screenshots/R1/TC-001.png"],
                                                 "occurrences": [{"run_id": "R1", "tc_id": "TC-001"}]}})

    preview = maintenance.delete_run(db, "R1", dry_run=True)
    assert preview["results"] == 2 and preview["screenshot_files"] == 1 and preview["linked_bugs"] == ["BUG-0001"]
    assert db.get_run("R1") is not None and report.exists()  # dry run changed nothing

    maintenance.delete_run(db, "R1")
    assert db.get_run("R1") is None and db.get_results("R1") == [] and db.list_reports() == []
    assert not report.exists()
    assert (get_data_dir() / "screenshots/R1/TC-001.png").exists()      # bug evidence survives
    assert not (get_data_dir() / "screenshots/R1/TC-002.png").exists()  # the rest is gone
    assert db.get_bug("BUG-0001") is not None
    with pytest.raises(ValueError):
        maintenance.delete_run(db, "R1")


def test_cleanup_orphans_dry_run_then_real(db):
    add_run(db, "R1", "2026-01-01T10:00:00", {"TC-001": "FAIL"}, shots=True)
    ghost = get_data_dir() / "screenshots" / "DELETED_RUN" / "x.png"
    ghost.parent.mkdir(parents=True)
    ghost.write_bytes(b"png")
    db.add_report("run", "R1", "html", "reports/missing.html")

    found = maintenance.cleanup_orphans(db)  # dry run by default
    assert found["reports_missing_file"] and found["orphan_screenshot_folders"] == [{"folder": "DELETED_RUN", "files": 1}]
    assert ghost.exists() and db.list_reports()

    maintenance.cleanup_orphans(db, dry_run=False)
    assert not ghost.exists() and db.list_reports() == []
    assert (get_data_dir() / "screenshots/R1/TC-001.png").exists()  # screenshots of known runs untouched


# ------------------------------------------------------------------ integrity
def test_integrity_check_detects_and_repair_fixes_duplicates(db):
    add_run(db, "R1", "2026-01-01T10:00:00", {"TC-001": "PASS"})
    assert maintenance.integrity_check(db)["ok"]
    db._x("INSERT INTO results(run_id, tc_id, status) VALUES('R1', 'TC-001', 'PASS')")
    db._x("INSERT INTO results(run_id, tc_id, status) VALUES('GHOST', 'TC-009', 'PASS')")
    check = maintenance.integrity_check(db)
    assert not check["ok"] and len(check["problems"]) == 2
    assert maintenance.repair(db)["result_rows_removed"] == 2
    assert maintenance.integrity_check(db)["ok"] and len(db.get_results("R1")) == 1


def test_ensure_indexes_is_repeatable(db):
    maintenance.ensure_indexes(db)
    maintenance.ensure_indexes(db)
    names = {r["name"] for r in db._q("SELECT name FROM sqlite_master WHERE type='index'")}
    assert {"idx_results_run", "idx_runs_started"} <= names


# ------------------------------------------------------------------ backup / restore
def test_backup_and_restore_roundtrip(db):
    seed_cases(db)
    add_run(db, "R1", "2026-01-01T10:00:00", {"TC-001": "FAIL"}, shots=True)
    archive = maintenance.backup(db)
    with zipfile.ZipFile(archive) as z:
        assert "istqb.db" in z.namelist() and "screenshots/R1/TC-001.png" in z.namelist()

    maintenance.delete_run(db, "R1")
    assert db.get_run("R1") is None

    maintenance.restore_backup(archive)
    restored = Database()
    assert restored.get_run("R1") is not None and len(restored.get_results("R1")) == 1
    assert (get_data_dir() / "screenshots/R1/TC-001.png").exists()
    assert list(get_data_dir().glob("istqb.db.bak-*"))  # the previous database was kept


def test_restore_rejects_unsafe_archives(tmp_path, db):
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("istqb.db", b"x")
        z.writestr("../escape.txt", b"x")
    with pytest.raises(ValueError):
        maintenance.restore_backup(evil)
    not_a_backup = tmp_path / "other.zip"
    with zipfile.ZipFile(not_a_backup, "w") as z:
        z.writestr("hello.txt", b"x")
    with pytest.raises(ValueError):
        maintenance.restore_backup(not_a_backup)


# ------------------------------------------------------------------ exports
def test_test_case_exports_follow_the_required_fields(db):
    seed_cases(db)
    cases = json.loads(maintenance.export_test_cases_json(db))
    assert [list(c) for c in cases] == [maintenance.TC_FIELDS] * 2
    rows = list(csv.DictReader(io.StringIO(maintenance.export_test_cases_csv(db))))
    assert rows[0]["id"] == "TC-001" and rows[0]["steps"].count(" | ") == 2 and rows[0]["approved"] == "no"
    assert maintenance.export_test_cases_csv(db, approved_only=True).strip().count("\n") == 0  # header only


def test_run_csv_and_full_export_hide_secrets(db):
    seed_cases(db)
    add_run(db, "R1", "2026-01-01T10:00:00", {"TC-001": "FAIL"})
    rows = list(csv.DictReader(io.StringIO(maintenance.run_results_csv(db, "R1"))))
    assert rows[0]["tc_id"] == "TC-001" and rows[0]["status"] == "FAIL" and rows[0]["objective"] == "Verify login"
    db.set_setting("tester", "Alice")
    db.set_setting("site_password", "hunter2")
    dump = json.loads(maintenance.export_all_json(db))
    assert dump["settings"] == {"tester": "Alice"} and dump["runs"][0]["results"][0]["tc_id"] == "TC-001"
    assert "hunter2" not in json.dumps(dump)


# ------------------------------------------------------------------ history report
def test_history_report_renders_and_is_registered(db):
    seed_cases(db)
    add_run(db, "R1", "2026-01-01T10:00:00", {"TC-001": "PASS", "TC-002": "PASS"})
    add_run(db, "R2", "2026-01-02T10:00:00", {"TC-001": "FAIL", "TC-002": "PASS"})
    page = history_report.render_history_report(db)
    for text in ("Project History Report", "Regressions", "TC-001", "AC-01-2", "FAILING", "PASSING"):
        assert text in page
    path = history_report.save_history_report(db)
    assert path.exists() and db.list_reports()[0]["report_type"] == "history"


def test_history_report_works_on_an_empty_project(db):
    page = history_report.render_history_report(db)
    assert "No run yet." in page and "At least two runs" in page
