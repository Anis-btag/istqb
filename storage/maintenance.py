"""Data maintenance: delete runs, clean up files, backup/restore, exports, integrity checks.

Everything that deletes anything supports dry_run=True so the interface can show
what WOULD be removed before the tester confirms.
"""
from __future__ import annotations

import csv
import io
import json
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from config import get_data_dir, get_db_path, reports_dir, screenshots_dir
from storage.db import Database

INDEXES = """
CREATE INDEX IF NOT EXISTS idx_results_run ON results(run_id);
CREATE INDEX IF NOT EXISTS idx_results_tc ON results(tc_id);
CREATE INDEX IF NOT EXISTS idx_results_status ON results(status);
CREATE INDEX IF NOT EXISTS idx_runs_started ON runs(started_at);
CREATE INDEX IF NOT EXISTS idx_reports_ref ON reports(report_type, ref_id);
CREATE INDEX IF NOT EXISTS idx_test_cases_feature ON test_cases(feature_id);
"""
SECRET_HINTS = ("password", "secret", "token", "api_key", "apikey")
TC_FIELDS = ["id", "user_story", "objective", "preconditions", "test_data", "steps",
             "expected_result", "type", "technique", "acceptance_criterion"]


def ensure_indexes(db: Database) -> None:
    """Create the indexes that speed up history queries. Safe to call on every start."""
    with db._conn() as conn:
        conn.executescript(INDEXES)


# ------------------------------------------------------------------ file helpers
def _safe_path(rel: str) -> Path | None:
    """Resolve a stored relative path, refusing anything that escapes the data directory."""
    if not rel:
        return None
    base = get_data_dir().resolve()
    path = (base / rel).resolve()
    return path if base in path.parents else None


def _bug_screenshots(db: Database) -> set[str]:
    """Screenshots attached to bug reports: they must survive when a run is deleted."""
    refs: set[str] = set()
    for bug in db.list_bugs():
        refs.update(p.replace("\\", "/") for p in (bug.get("evidence") or {}).get("screenshots", []))
    return refs


def _run_screenshot_files(run_id: str) -> list[Path]:
    folder = _safe_path(f"screenshots/{run_id}")
    return [f for f in folder.rglob("*") if f.is_file()] if folder and folder.is_dir() else []


def _unlink(path: Path | None) -> bool:
    if path and path.is_file():
        path.unlink()
        return True
    return False


# ------------------------------------------------------------------ delete
def delete_report(db: Database, report_id: int, delete_file: bool = True) -> bool:
    rows = db._q("SELECT * FROM reports WHERE id=?", (report_id,))
    if not rows:
        return False
    if delete_file:
        _unlink(_safe_path(rows[0]["path"]))
    db._x("DELETE FROM reports WHERE id=?", (report_id,))
    return True


def delete_run(db: Database, run_id: str, delete_files: bool = True, dry_run: bool = False) -> dict:
    """Delete a run with its results, its report records/files and its screenshots.

    Screenshots that a bug report uses as evidence are kept. Bugs themselves are never
    deleted; `linked_bugs` lists bugs whose evidence mentions this run so the interface can warn.
    """
    if db.get_run(run_id) is None:
        raise ValueError(f"Unknown run {run_id}")
    results = db.get_results(run_id)
    keep = _bug_screenshots(db)
    files = [f for f in _run_screenshot_files(run_id)
             if f.relative_to(get_data_dir().resolve()).as_posix() not in keep]
    reports = db._q("SELECT * FROM reports WHERE report_type='run' AND ref_id=?", (run_id,))
    linked = sorted({b["bug_id"] for b in db.list_bugs()
                     if any(o.get("run_id") == run_id for o in (b.get("evidence") or {}).get("occurrences", []))})
    summary = {"run_id": run_id, "results": len(results), "report_records": len(reports),
               "screenshot_files": len(files) if delete_files else 0, "linked_bugs": linked, "dry_run": dry_run}
    if dry_run:
        return summary
    db._x("DELETE FROM results WHERE run_id=?", (run_id,))
    db._x("DELETE FROM runs WHERE run_id=?", (run_id,))
    for r in reports:
        delete_report(db, r["id"], delete_file=delete_files)
    if delete_files:
        for f in files:
            _unlink(f)
        folder = _safe_path(f"screenshots/{run_id}")
        if folder and folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    return summary


def find_orphans(db: Database) -> dict:
    """Things left behind: report records whose file is gone, and screenshot folders of deleted runs."""
    missing = [r["id"] for r in db.list_reports() if not (p := _safe_path(r["path"])) or not p.exists()]
    known = {r["run_id"] for r in db._q("SELECT run_id FROM runs")}
    keep = _bug_screenshots(db)
    folders = []
    for folder in screenshots_dir().iterdir():
        if folder.is_dir() and folder.name not in known:
            files = [f for f in folder.rglob("*") if f.is_file()
                     and f.relative_to(get_data_dir().resolve()).as_posix() not in keep]
            if files:
                folders.append({"folder": folder.name, "files": len(files)})
    return {"reports_missing_file": missing, "orphan_screenshot_folders": folders}


def cleanup_orphans(db: Database, dry_run: bool = True) -> dict:
    """Remove what find_orphans reports. Dry run by default."""
    orphans = find_orphans(db)
    if not dry_run:
        for rid in orphans["reports_missing_file"]:
            delete_report(db, rid, delete_file=False)
        keep = _bug_screenshots(db)
        base = get_data_dir().resolve()
        for item in orphans["orphan_screenshot_folders"]:
            for f in _run_screenshot_files(item["folder"]):
                if f.relative_to(base).as_posix() not in keep:
                    _unlink(f)
            folder = _safe_path(f"screenshots/{item['folder']}")
            if folder and folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
    return {**orphans, "dry_run": dry_run}


# ------------------------------------------------------------------ integrity / repair
def integrity_check(db: Database) -> dict:
    """SQLite integrity plus consistency checks between tables. `problems` should be empty."""
    problems: list[str] = []
    sqlite_state = db._q("PRAGMA integrity_check")[0]["integrity_check"]
    if sqlite_state != "ok":
        problems.append(f"SQLite integrity check: {sqlite_state}")
    scalar = lambda sql: db._q(sql)[0]["n"]
    dup_results = scalar("SELECT COUNT(*) AS n FROM (SELECT 1 FROM results GROUP BY run_id, tc_id HAVING COUNT(*) > 1)")
    orphan_results = scalar("SELECT COUNT(*) AS n FROM results WHERE run_id NOT IN (SELECT run_id FROM runs)")
    bad_dup_refs = scalar("SELECT COUNT(*) AS n FROM bugs WHERE duplicate_of IS NOT NULL AND duplicate_of <> '' "
                          "AND duplicate_of NOT IN (SELECT bug_id FROM bugs)")
    if dup_results:
        problems.append(f"{dup_results} (run, test case) pair(s) have duplicated result rows (run repair()).")
    if orphan_results:
        problems.append(f"{orphan_results} result row(s) belong to a run that does not exist.")
    if bad_dup_refs:
        problems.append(f"{bad_dup_refs} bug(s) point to a duplicate_of bug that does not exist.")
    info = {
        "results_for_deleted_test_cases": scalar("SELECT COUNT(*) AS n FROM results WHERE tc_id NOT IN (SELECT tc_id FROM test_cases)"),
        "test_cases_without_requirement": scalar("SELECT COUNT(*) AS n FROM test_cases WHERE feature_id NOT IN (SELECT id FROM requirements)"),
    }
    return {"ok": not problems, "problems": problems, "info": info}


def repair(db: Database) -> dict:
    """Fix what can be fixed safely: duplicated result rows and results of missing runs."""
    before = db._q("SELECT COUNT(*) AS n FROM results")[0]["n"]
    db._x("DELETE FROM results WHERE id NOT IN (SELECT MAX(id) FROM results GROUP BY run_id, tc_id)")
    db._x("DELETE FROM results WHERE run_id NOT IN (SELECT run_id FROM runs)")
    after = db._q("SELECT COUNT(*) AS n FROM results")[0]["n"]
    return {"result_rows_removed": before - after}


# ------------------------------------------------------------------ backup / restore
def backup(db: Database, out_dir: str | Path | None = None) -> Path:
    """Zip a consistent copy of the database plus screenshots and reports."""
    out_dir = Path(out_dir) if out_dir else get_data_dir() / "backups"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"backup_{datetime.now():%Y%m%d_%H%M%S}.zip"
    base = get_data_dir()
    with tempfile.TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / "istqb.db"
        src, dst = sqlite3.connect(db.path), sqlite3.connect(snapshot)
        try:
            src.backup(dst)  # safe even while the app is using the database
        finally:
            dst.close()
            src.close()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(snapshot, "istqb.db")
            for folder in (screenshots_dir(), reports_dir()):
                for f in folder.rglob("*"):
                    if f.is_file() and f != out:
                        z.write(f, f.relative_to(base).as_posix())
    return out


def restore_backup(zip_path: str | Path) -> Path:
    """Replace the current database and files with a backup. Close the app first.

    The current database is kept next to it as istqb.db.bak-<timestamp>.
    """
    base = get_data_dir().resolve()
    db_path = get_db_path()
    with zipfile.ZipFile(zip_path) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        if "istqb.db" not in names:
            raise ValueError("Not a valid backup: istqb.db is missing.")
        for n in names:
            if n != "istqb.db":
                target = (base / n).resolve()
                if not n.startswith(("screenshots/", "reports/")) or base not in target.parents:
                    raise ValueError(f"Unsafe path in backup: {n}")
        if db_path.exists():
            shutil.copy2(db_path, db_path.with_name(f"{db_path.name}.bak-{datetime.now():%Y%m%d_%H%M%S}"))
        db_path.write_bytes(z.read("istqb.db"))
        for n in names:
            if n != "istqb.db":
                target = base / n
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(n))
    return db_path


# ------------------------------------------------------------------ exports (return text, the UI offers the download)
def _csv_text(header: list[str], rows: list[list]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    writer.writerows(rows)
    return buf.getvalue()


def export_test_cases_json(db: Database, feature_id: str | None = None, approved_only: bool = False) -> str:
    """Validated test cases in the exact 10-field format required by the project statement."""
    cases = [t["data"] for t in db.list_test_cases(feature_id) if t["approved"] or not approved_only]
    return json.dumps(cases, ensure_ascii=False, indent=2)


def export_test_cases_csv(db: Database, feature_id: str | None = None, approved_only: bool = False) -> str:
    """Same content as CSV (steps joined with ' | ', test data as JSON), plus translation status and approval."""
    rows = []
    for t in db.list_test_cases(feature_id):
        if approved_only and not t["approved"]:
            continue
        d = t["data"]
        rows.append([json.dumps(d.get(f), ensure_ascii=False) if f == "test_data"
                     else " | ".join(d.get(f, [])) if f == "steps" else d.get(f, "") for f in TC_FIELDS]
                    + [t["translation_status"], "yes" if t["approved"] else "no"])
    return _csv_text(TC_FIELDS + ["translation_status", "approved"], rows)


def run_results_csv(db: Database, run_id: str) -> str:
    """One run's results as CSV (for Excel / the written report)."""
    if db.get_run(run_id) is None:
        raise ValueError(f"Unknown run {run_id}")
    objectives = {t["tc_id"]: t["data"].get("objective", "") for t in db.list_test_cases()}
    header = ["tc_id", "objective", "status", "duration_s", "failed_step", "expected", "actual", "error",
              "url", "screenshot", "blocked_reason"]
    rows = [[r["tc_id"], objectives.get(r["tc_id"], ""), r["status"], r["duration_s"], r["failed_step"],
             r["expected"], r["actual"], r["error"], r["url"], r["screenshot"], r["blocked_reason"]]
            for r in db.get_results(run_id)]
    return _csv_text(header, rows)


def export_all(db: Database) -> dict:
    """Everything in the database as one JSON-serialisable dict (settings that look like secrets are dropped)."""
    runs = db.list_runs()
    settings = db._q("SELECT key, value FROM settings")
    return {
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "settings": {s["key"]: s["value"] for s in settings if not any(h in s["key"].lower() for h in SECRET_HINTS)},
        "requirements": db.list_requirements(),
        "test_cases": db.list_test_cases(),
        "runs": [{**r, "results": db.get_results(r["run_id"])} for r in runs],
        "bugs": db.list_bugs(),
        "reports": db.list_reports(),
    }


def export_all_json(db: Database) -> str:
    return json.dumps(export_all(db), ensure_ascii=False, indent=2)
