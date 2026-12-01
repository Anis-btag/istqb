"""Read-only history and statistics over runs, results, bugs and requirements.

Nothing in this module writes to the database.

Pass rate = PASS / (total - BLOCKED): BLOCKED tests were never executed,
so they must not lower (or raise) the pass rate.
"""
from __future__ import annotations

from datetime import datetime

from storage.db import Database

EXECUTED = ("PASS", "FAIL", "ERROR")
BAD = ("FAIL", "ERROR")
OPEN_STATUSES = ("Open", "In Progress", "Reopened")
DEFAULT_SUITE = "functional"


# ------------------------------------------------------------------ runs
def pass_rate(passed: int, total: int, blocked: int = 0) -> float | None:
    """Percentage of executed tests that passed, or None if nothing was executed."""
    executed = total - blocked
    return round(100 * passed / executed, 1) if executed > 0 else None


def run_suite(run: dict) -> str:
    """Suite name stored in the run config (e.g. functional, cross_browser, responsive, performance)."""
    return (run.get("config") or {}).get("suite") or DEFAULT_SUITE


def _decorate(run: dict) -> dict:
    return {**run, "suite": run_suite(run), "pass_rate": pass_rate(run["passed"], run["total"], run["blocked"])}


def list_runs(db: Database, browser: str | None = None, suite: str | None = None,
              since: str | None = None, until: str | None = None, limit: int | None = None) -> list[dict]:
    """Runs, newest first. `since`/`until` are ISO dates (YYYY-MM-DD) or datetimes."""
    sql, args = "SELECT * FROM runs WHERE 1=1", []
    if browser:
        sql += " AND browser=?"
        args.append(browser)
    if since:
        sql += " AND started_at>=?"
        args.append(since)
    if until:
        sql += " AND started_at<=?"
        args.append(until + "T23:59:59" if len(until) == 10 else until)
    rows = [_decorate(Database._run_row(r)) for r in db._q(sql + " ORDER BY started_at DESC, run_id DESC", tuple(args))]
    if suite:
        rows = [r for r in rows if r["suite"] == suite]
    return rows[:limit] if limit else rows


def trend(db: Database, last_n: int = 20, **filters) -> list[dict]:
    """The last N runs, oldest first, ready to plot (pass rate over time)."""
    keys = ("run_id", "started_at", "browser", "suite", "total", "passed", "failed", "errors", "blocked", "pass_rate")
    return [{k: r[k] for k in keys} for r in reversed(list_runs(db, limit=last_n, **filters))]


def compare_runs(db: Database, run_a: str, run_b: str) -> dict:
    """Compare two runs test by test (A = older/baseline, B = newer).

    regressions = PASS -> FAIL/ERROR, fixed = FAIL/ERROR -> PASS,
    still_failing = FAIL/ERROR in both, new/removed = test only in B / only in A.
    """
    for rid in (run_a, run_b):
        if db.get_run(rid) is None:
            raise ValueError(f"Unknown run {rid}")
    a = {r["tc_id"]: r["status"] for r in db.get_results(run_a)}
    b = {r["tc_id"]: r["status"] for r in db.get_results(run_b)}
    out: dict = {"regressions": [], "fixed": [], "still_failing": [], "new": [], "removed": [],
                 "other_changes": [], "unchanged": 0}
    for tc in sorted(set(a) | set(b)):
        sa, sb = a.get(tc), b.get(tc)
        item = {"tc_id": tc, "from": sa, "to": sb}
        if sa is None:
            out["new"].append(item)
        elif sb is None:
            out["removed"].append(item)
        elif sa == sb and sa not in BAD:
            out["unchanged"] += 1
        elif sa in BAD and sb in BAD:
            out["still_failing"].append(item)
        elif sa == "PASS" and sb in BAD:
            out["regressions"].append(item)
        elif sa in BAD and sb == "PASS":
            out["fixed"].append(item)
        else:
            out["other_changes"].append(item)
    return out


# ------------------------------------------------------------------ tests
def latest_status(db: Database) -> dict[str, dict]:
    """Most recent result of every test case: {tc_id: {status, run_id, run_started_at}}."""
    rows = db._q("SELECT res.tc_id, res.status, res.run_id, runs.started_at AS run_started_at "
                 "FROM results res JOIN runs ON runs.run_id = res.run_id ORDER BY runs.started_at, res.id")
    return {r["tc_id"]: r for r in rows}  # later rows overwrite earlier ones


def executions_of(db: Database, tc_id: str) -> list[dict]:
    """Every execution of one test case, oldest first."""
    return db._q("SELECT res.run_id, res.status, res.duration_s, res.failed_step, res.error, "
                 "runs.started_at AS run_started_at, runs.browser "
                 "FROM results res JOIN runs ON runs.run_id = res.run_id "
                 "WHERE res.tc_id=? ORDER BY runs.started_at, res.id", (tc_id,))


def flaky_tests(db: Database, min_runs: int = 3, window: int = 10) -> list[dict]:
    """Tests whose outcome keeps flipping between pass and fail/error.

    Looks at the last `window` executions (BLOCKED ignored). A test is flaky when
    it flipped at least twice; a single flip is a regression or a fix, not flakiness.
    """
    rows = db._q("SELECT res.tc_id, res.status FROM results res JOIN runs ON runs.run_id = res.run_id "
                 "WHERE res.status IN ('PASS','FAIL','ERROR') ORDER BY runs.started_at, res.id")
    by_tc: dict[str, list[bool]] = {}
    for r in rows:
        by_tc.setdefault(r["tc_id"], []).append(r["status"] == "PASS")
    out = []
    for tc_id, history in by_tc.items():
        recent = history[-window:]
        if len(recent) < min_runs:
            continue
        flips = sum(1 for x, y in zip(recent, recent[1:]) if x != y)
        if flips >= 2:
            out.append({"tc_id": tc_id, "executions": len(recent), "passes": sum(recent),
                        "failures": len(recent) - sum(recent), "flips": flips,
                        "flip_rate": round(flips / (len(recent) - 1), 2)})
    return sorted(out, key=lambda x: (-x["flip_rate"], x["tc_id"]))


def slowest_tests(db: Database, limit: int = 10) -> list[dict]:
    """Average and maximum duration per test case (executed tests only). Useful for the performance suite."""
    return db._q("SELECT tc_id, COUNT(*) AS executions, ROUND(AVG(duration_s), 2) AS avg_duration_s, "
                 "ROUND(MAX(duration_s), 2) AS max_duration_s FROM results "
                 "WHERE status IN ('PASS','FAIL','ERROR') GROUP BY tc_id "
                 "ORDER BY avg_duration_s DESC, tc_id LIMIT ?", (limit,))


# ------------------------------------------------------------------ traceability
def traceability_matrix(db: Database) -> list[dict]:
    """One row per acceptance criterion: which test cases cover it and how they last ran.

    coverage: NOT COVERED (no test case) | NOT RUN | FAILING | PASSING | PARTIAL
    """
    by_ac: dict[str, list[str]] = {}
    for tc in db.list_test_cases():
        by_ac.setdefault(tc["data"].get("acceptance_criterion", ""), []).append(tc["tc_id"])
    latest = latest_status(db)
    rows = []
    for req in db.list_requirements():
        for ac in req.get("acceptance_criteria", []):
            ids = by_ac.get(ac["id"], [])
            statuses = {i: latest[i]["status"] for i in ids if i in latest}
            executed = [s for s in statuses.values() if s in EXECUTED]
            if not ids:
                state = "NOT COVERED"
            elif not executed:
                state = "NOT RUN"
            elif any(s in BAD for s in executed):
                state = "FAILING"
            elif len(executed) == len(ids):
                state = "PASSING"
            else:
                state = "PARTIAL"
            rows.append({"requirement_id": req["id"], "requirement": req.get("title", ""),
                         "criterion_id": ac["id"], "criterion": ac.get("description") or ac.get("text", ""),
                         "test_cases": ids, "latest_statuses": statuses, "coverage": state})
    return rows


def traceability_summary(matrix: list[dict]) -> dict:
    """Counts per coverage state plus the percentage of criteria that have at least one test case."""
    counts: dict[str, int] = {}
    for row in matrix:
        counts[row["coverage"]] = counts.get(row["coverage"], 0) + 1
    total = len(matrix)
    covered = total - counts.get("NOT COVERED", 0)
    return {"total_criteria": total, "by_state": counts,
            "covered_percent": round(100 * covered / total, 1) if total else None}


# ------------------------------------------------------------------ bugs & overview
def bug_statistics(db: Database) -> dict:
    bugs = db.list_bugs()

    def count(key: str) -> dict[str, int]:
        out: dict[str, int] = {}
        for b in bugs:
            label = b.get(key) or "(none)"
            out[label] = out.get(label, 0) + 1
        return out

    days = []
    for b in bugs:
        if b.get("date_opened") and b.get("date_closed"):
            try:
                delta = datetime.fromisoformat(b["date_closed"]) - datetime.fromisoformat(b["date_opened"])
                days.append(delta.total_seconds() / 86400)
            except ValueError:
                continue
    return {"total": len(bugs), "open": sum(b["status"] in OPEN_STATUSES for b in bugs),
            "by_status": count("status"), "by_severity": count("severity"), "by_module": count("module"),
            "avg_days_to_close": round(sum(days) / len(days), 1) if days else None}


def overview(db: Database) -> dict:
    """Headline numbers for a dashboard."""
    runs = list_runs(db)
    return {"requirements": len(db.list_requirements()), "test_cases": len(db.list_test_cases()),
            "runs": len(runs), "reports": len(db.list_reports()),
            "failures_to_review": len(db.list_failures("pending")),
            "last_run": runs[0] if runs else None, "bugs": bug_statistics(db)}
