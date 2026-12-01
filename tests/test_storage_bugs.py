import pytest

from bugs import service as svc
from execution.models import CaseResult, RunResult
from storage.db import Database
from tests.conftest import FEATURE, make_tc


def seed_run(db, tc_status="FAIL", run_id="RUN-1", tc_id="TC-001", actual="text was 'Login'", step="Verify: products page"):
    db.upsert_requirement(FEATURE)
    if db.get_test_case(tc_id) is None:
        db.save_test_cases("US-01", [make_tc(int(tc_id[3:]))])
    run = RunResult(run_id, "Proj", "http://site/", "2026-01-01T10:00:00", "2026-01-01T10:00:05", 5.0, "chromium",
                    {"browser": "chromium 1"}, {})
    run.results = [CaseResult(tc_id, tc_status, 1.2, "2026-01-01T10:00:01", [], 4, step, "Products shown", actual,
                              "assert failed", "http://site/x", "screenshots/a.png", [], "")]
    db.save_run(run.to_dict())
    return db.get_results(run_id)[0]


def draft_for(db, result):
    tc = db.get_test_case(result["tc_id"])["data"]
    run = db.get_run(result["run_id"])
    return svc.build_bug_draft(result, tc, db.get_requirement("US-01"), run, {"tester": "Alice", "app_version": "1.2"})


def test_data_persists_across_database_instances(db):
    seed_run(db)
    db.set_setting("tester", "Alice")
    again = Database(db.path)
    assert again.get_run("RUN-1")["failed"] == 1 and again.get_setting("tester") == "Alice"
    assert again.get_requirement("US-01")["title"] == "User login" and again.get_test_case("TC-001")


def test_test_case_ids_stay_unique_across_features(db):
    db.save_test_cases("US-01", [make_tc(1), make_tc(2, "AC-01-2")])
    mapping = db.save_test_cases("US-02", [make_tc(1, user_story="US-02")])
    ids = [t["tc_id"] for t in db.list_test_cases()]
    assert mapping == {"TC-001": "TC-003"} and len(ids) == len(set(ids)) == 3
    assert db.get_test_case("TC-003")["data"]["id"] == "TC-003"
    db.save_test_cases("US-02", [make_tc(1, user_story="US-02")], replace=True)
    assert len(db.list_test_cases("US-02")) == 1


def test_editing_test_case_resets_translation(db):
    db.save_test_cases("US-01", [make_tc(1)])
    db.set_executable("TC-001", [{"action": "navigate", "value": ""}], "READY", [], True)
    db.update_test_case("TC-001", make_tc(1, objective="changed"))
    tc = db.get_test_case("TC-001")
    assert tc["translation_status"] == "NONE" and tc["executable"] is None and not tc["approved"]


def test_failed_result_is_pending_review_and_pass_is_not(db):
    seed_run(db, "FAIL")
    seed_run(db, "PASS", run_id="RUN-2")
    assert [f["run_id"] for f in db.list_failures("pending")] == ["RUN-1"]


def test_bug_draft_contains_all_traceability_and_evidence(db):
    d = draft_for(db, seed_run(db))
    assert d["reference"] == {"requirement": "US-01", "acceptance_criterion": "AC-01-1", "test_case": "TC-001", "run_id": "RUN-1", "website": "http://site/"}
    assert d["evidence"]["screenshots"] == ["screenshots/a.png"] and d["evidence"]["urls"] == ["http://site/x"]
    assert d["reporter"] == "Alice" and d["version"] == "1.2" and d["status"] == "Open"
    assert d["expected_result"] == "The products page is displayed." and d["severity"] in ("Major", "Critical", "Minor")
    assert "secret_sauce" not in " ".join(d["steps_to_reproduce"])


def test_confirm_creates_bug_with_all_fields_and_marks_failure(db):
    r = seed_run(db)
    bug_id = svc.confirm_new_bug(db, draft_for(db, r), r["id"])
    bug = db.get_bug(bug_id)
    assert bug_id == "BUG-0001" and bug["severity"] in ("Low", "Minor", "Major", "Critical")
    for f in ("title description module version preconditions steps_to_reproduce expected_result actual_result impact evidence "
              "reference reporter status assigned_to fixed_by date_opened date_closed severity").split():
        assert f in bug
    assert db.get_result(r["id"])["review_status"] == "confirmed" and db.get_result(r["id"])["bug_id"] == bug_id


def test_dismissed_failure_creates_no_bug(db):
    r = seed_run(db)
    svc.dismiss_failure(db, r["id"])
    assert db.list_bugs() == [] and db.get_result(r["id"])["review_status"] == "dismissed"


def test_incomplete_bug_is_rejected(db):
    r = seed_run(db)
    d = draft_for(db, r)
    d["title"] = ""
    with pytest.raises(ValueError):
        svc.confirm_new_bug(db, d, r["id"])
    d.update(title="x", severity="Catastrophic")
    with pytest.raises(ValueError):
        svc.confirm_new_bug(db, d, r["id"])


def test_duplicate_detection_flags_similar_and_ignores_unrelated(db):
    r1 = seed_run(db)
    svc.confirm_new_bug(db, draft_for(db, r1), r1["id"])
    r2 = seed_run(db, run_id="RUN-2")                       # same failure again, later run
    dups = svc.find_duplicates(db, draft_for(db, r2))
    assert dups and dups[0].bug_id == "BUG-0001" and dups[0].score >= 0.8 and "same test case" in dups[0].reasons
    db.save_test_cases("US-01", [make_tc(2, "AC-01-2", objective="Verify checkout total", expected_result="Total is $10")])
    r3 = seed_run(db, run_id="RUN-3", tc_id="TC-002", actual="Total element missing", step="Verify: checkout total")
    d3 = draft_for(db, r3)
    d3.update(module="Checkout", title="[TC-002] Checkout total missing", description="Totals do not render on cart page")
    assert svc.find_duplicates(db, d3) == []
    assert len(db.list_bugs()) == 1                          # detection alone never creates/merges anything


def test_tester_can_link_failure_to_existing_bug_without_new_report(db):
    r1 = seed_run(db)
    bug_id = svc.confirm_new_bug(db, draft_for(db, r1), r1["id"])
    r2 = seed_run(db, run_id="RUN-2")
    svc.link_to_existing(db, bug_id, r2)
    bug = db.get_bug(bug_id)
    assert len(db.list_bugs()) == 1 and len(bug["evidence"]["occurrences"]) == 2
    assert db.get_result(r2["id"])["bug_id"] == bug_id


def test_status_workflow_dates_and_duplicate_marking(db):
    r1 = seed_run(db)
    b1 = svc.confirm_new_bug(db, draft_for(db, r1), r1["id"])
    r2 = seed_run(db, run_id="RUN-2")
    b2 = svc.confirm_new_bug(db, draft_for(db, r2), r2["id"])
    svc.update_status(db, b1, "In Progress", assigned_to="Dev Bob")
    assert db.get_bug(b1)["date_closed"] == "" and db.get_bug(b1)["assigned_to"] == "Dev Bob"
    svc.update_status(db, b1, "Closed", fixed_by="Dev Bob")
    assert db.get_bug(b1)["date_closed"] and db.get_bug(b1)["fixed_by"] == "Dev Bob"
    svc.update_status(db, b1, "Reopened")
    assert db.get_bug(b1)["date_closed"] == ""
    svc.mark_duplicate(db, b2, b1)
    assert db.get_bug(b2)["status"] == "Duplicate" and db.get_bug(b2)["duplicate_of"] == b1 and db.get_bug(b2)["date_closed"]
    with pytest.raises(ValueError):
        svc.update_status(db, b1, "Banana")
    with pytest.raises(ValueError):
        svc.mark_duplicate(db, b1, b1)


def test_search_and_filter(db):
    r1 = seed_run(db)
    b1 = svc.confirm_new_bug(db, draft_for(db, r1), r1["id"])
    svc.update_status(db, b1, "In Progress")
    assert db.list_bugs(search="products") and not db.list_bugs(search="zzz")
    assert db.list_bugs(status="In Progress") and not db.list_bugs(status="Closed")
    assert not db.list_bugs(severity="Low") or db.get_bug(b1)["severity"] == "Low"
