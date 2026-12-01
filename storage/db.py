"""SQLite persistence for requirements, test cases, runs, bugs and report history."""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from config import get_db_path

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS requirements (id TEXT PRIMARY KEY, data TEXT NOT NULL, updated_at TEXT);
CREATE TABLE IF NOT EXISTS test_cases (
    tc_id TEXT PRIMARY KEY, feature_id TEXT NOT NULL, data TEXT NOT NULL,
    executable TEXT, translation_status TEXT DEFAULT 'NONE', translation_notes TEXT DEFAULT '[]',
    approved INTEGER DEFAULT 0, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY, project_name TEXT, website_url TEXT, started_at TEXT, finished_at TEXT,
    duration_s REAL, browser TEXT, environment TEXT, config TEXT,
    total INTEGER, passed INTEGER, failed INTEGER, blocked INTEGER, errors INTEGER);
CREATE TABLE IF NOT EXISTS results (
    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, tc_id TEXT NOT NULL, status TEXT NOT NULL,
    duration_s REAL, started_at TEXT, failed_step_index INTEGER, failed_step TEXT, expected TEXT, actual TEXT,
    error TEXT, url TEXT, screenshot TEXT, steps_log TEXT, console_log TEXT, blocked_reason TEXT,
    review_status TEXT DEFAULT 'n/a', bug_id TEXT);
CREATE TABLE IF NOT EXISTS bugs (
    bug_id TEXT PRIMARY KEY, title TEXT, description TEXT, module TEXT, version TEXT, preconditions TEXT,
    steps_to_reproduce TEXT, expected_result TEXT, actual_result TEXT, impact TEXT, evidence TEXT,
    reference TEXT, reporter TEXT, status TEXT, assigned_to TEXT, fixed_by TEXT, date_opened TEXT,
    date_closed TEXT, severity TEXT, duplicate_of TEXT, bugzilla_id TEXT);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT, report_type TEXT, ref_id TEXT, fmt TEXT, path TEXT, created_at TEXT);
"""

BUG_JSON_FIELDS = ("steps_to_reproduce", "evidence", "reference")
BUG_STATUSES = ["Open", "In Progress", "Resolved", "Closed", "Reopened", "Duplicate", "False Bug", "Won't Fix"]
CLOSED_STATUSES = {"Closed", "Duplicate", "False Bug", "Won't Fix"}
SEVERITIES = ["Low", "Minor", "Major", "Critical"]


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Database:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else get_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _q(self, sql: str, args: tuple = ()) -> list[dict]:
        with self._conn() as conn:
            return [dict(r) for r in conn.execute(sql, args).fetchall()]

    def _x(self, sql: str, args: tuple = ()) -> int:
        with self._conn() as conn:
            return conn.execute(sql, args).lastrowid

    # ----------------------------------------------------------------- settings
    def get_setting(self, key: str, default: str = "") -> str:
        rows = self._q("SELECT value FROM settings WHERE key=?", (key,))
        return rows[0]["value"] if rows else default

    def set_setting(self, key: str, value: str) -> None:
        self._x("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    # ----------------------------------------------------------------- requirements
    def upsert_requirement(self, feature: dict) -> None:
        self._x("INSERT INTO requirements(id,data,updated_at) VALUES(?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at",
                (feature["id"], json.dumps(feature, ensure_ascii=False), now()))

    def list_requirements(self) -> list[dict]:
        return [json.loads(r["data"]) for r in self._q("SELECT data FROM requirements ORDER BY id")]

    def get_requirement(self, feature_id: str) -> dict | None:
        rows = self._q("SELECT data FROM requirements WHERE id=?", (feature_id,))
        return json.loads(rows[0]["data"]) if rows else None

    def delete_requirement(self, feature_id: str) -> None:
        self._x("DELETE FROM requirements WHERE id=?", (feature_id,))

    # ----------------------------------------------------------------- test cases
    def _next_tc_number(self, extra: set[str]) -> int:
        ids = [r["tc_id"] for r in self._q("SELECT tc_id FROM test_cases")] + list(extra)
        nums = [int(m.group(1)) for i in ids if (m := re.fullmatch(r"TC-(\d+)", i))]
        return max(nums, default=0) + 1

    def save_test_cases(self, feature_id: str, cases: list[dict], replace: bool = False) -> dict[str, str]:
        """Store test cases; IDs stay unique project-wide. Returns {old_id: new_id} for renumbered cases."""
        if replace:
            self._x("DELETE FROM test_cases WHERE feature_id=?", (feature_id,))
        existing = {r["tc_id"] for r in self._q("SELECT tc_id FROM test_cases")}
        taken, mapping = set(existing), {}
        for case in cases:
            case = dict(case)
            old = case["id"]
            if old in taken:
                new = f"TC-{self._next_tc_number(taken):03d}"
                case["id"], mapping[old] = new, new
            taken.add(case["id"])
            self._x("INSERT INTO test_cases(tc_id,feature_id,data,created_at,updated_at) VALUES(?,?,?,?,?)",
                    (case["id"], feature_id, json.dumps(case, ensure_ascii=False), now(), now()))
        return mapping

    @staticmethod
    def _tc_row(row: dict) -> dict:
        return {**row, "data": json.loads(row["data"]),
                "executable": json.loads(row["executable"]) if row["executable"] else None,
                "translation_notes": json.loads(row["translation_notes"] or "[]"), "approved": bool(row["approved"])}

    def list_test_cases(self, feature_id: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM test_cases", ()
        if feature_id:
            sql, args = sql + " WHERE feature_id=?", (feature_id,)
        return [self._tc_row(r) for r in self._q(sql + " ORDER BY tc_id", args)]

    def get_test_case(self, tc_id: str) -> dict | None:
        rows = self._q("SELECT * FROM test_cases WHERE tc_id=?", (tc_id,))
        return self._tc_row(rows[0]) if rows else None

    def update_test_case(self, tc_id: str, data: dict) -> None:
        """Replace the stored test case content; resets translation because the steps may have changed."""
        self._x("UPDATE test_cases SET data=?, executable=NULL, translation_status='NONE', translation_notes='[]', "
                "approved=0, updated_at=? WHERE tc_id=?", (json.dumps(data, ensure_ascii=False), now(), tc_id))

    def set_executable(self, tc_id: str, actions: list[dict] | None, status: str, notes: list[str], approved: bool = False) -> None:
        self._x("UPDATE test_cases SET executable=?, translation_status=?, translation_notes=?, approved=?, updated_at=? WHERE tc_id=?",
                (json.dumps(actions, ensure_ascii=False) if actions is not None else None, status,
                 json.dumps(notes, ensure_ascii=False), int(approved), now(), tc_id))

    def delete_test_case(self, tc_id: str) -> None:
        self._x("DELETE FROM test_cases WHERE tc_id=?", (tc_id,))

    # ----------------------------------------------------------------- runs & results
    def save_run(self, run: dict) -> None:
        res = run["results"]
        count = lambda s: sum(1 for r in res if r["status"] == s)
        self._x("INSERT OR REPLACE INTO runs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            run["run_id"], run["project_name"], run["website_url"], run["started_at"], run["finished_at"],
            run["duration_s"], run["browser"], json.dumps(run["environment"]), json.dumps(run["config"]),
            len(res), count("PASS"), count("FAIL"), count("BLOCKED"), count("ERROR")))
        self._x("DELETE FROM results WHERE run_id=?", (run["run_id"],))
        for r in res:
            review = "pending" if r["status"] in ("FAIL", "ERROR") else "n/a"
            self._x("INSERT INTO results(run_id,tc_id,status,duration_s,started_at,failed_step_index,failed_step,expected,"
                    "actual,error,url,screenshot,steps_log,console_log,blocked_reason,review_status) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (run["run_id"], r["tc_id"], r["status"], r["duration_s"], r["started_at"], r["failed_step_index"],
                     r["failed_step"], r["expected"], r["actual"], r["error"], r["url"], r["screenshot"],
                     json.dumps(r["steps_log"], ensure_ascii=False), json.dumps(r["console_log"], ensure_ascii=False),
                     r["blocked_reason"], review))

    @staticmethod
    def _run_row(row: dict) -> dict:
        return {**row, "environment": json.loads(row["environment"] or "{}"), "config": json.loads(row["config"] or "{}")}

    def list_runs(self) -> list[dict]:
        return [self._run_row(r) for r in self._q("SELECT * FROM runs ORDER BY started_at DESC, run_id DESC")]

    def get_run(self, run_id: str) -> dict | None:
        rows = self._q("SELECT * FROM runs WHERE run_id=?", (run_id,))
        return self._run_row(rows[0]) if rows else None

    @staticmethod
    def _result_row(row: dict) -> dict:
        return {**row, "steps_log": json.loads(row["steps_log"] or "[]"), "console_log": json.loads(row["console_log"] or "[]")}

    def get_results(self, run_id: str) -> list[dict]:
        return [self._result_row(r) for r in self._q("SELECT * FROM results WHERE run_id=? ORDER BY id", (run_id,))]

    def get_result(self, result_id: int) -> dict | None:
        rows = self._q("SELECT * FROM results WHERE id=?", (result_id,))
        return self._result_row(rows[0]) if rows else None

    def list_failures(self, review_status: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM results WHERE status IN ('FAIL','ERROR')", ()
        if review_status:
            sql, args = sql + " AND review_status=?", (review_status,)
        return [self._result_row(r) for r in self._q(sql + " ORDER BY id DESC", args)]

    def set_review(self, result_id: int, review_status: str, bug_id: str | None = None) -> None:
        self._x("UPDATE results SET review_status=?, bug_id=? WHERE id=?", (review_status, bug_id, result_id))

    # ----------------------------------------------------------------- bugs
    def next_bug_id(self) -> str:
        nums = [int(m.group(1)) for r in self._q("SELECT bug_id FROM bugs") if (m := re.fullmatch(r"BUG-(\d+)", r["bug_id"]))]
        return f"BUG-{max(nums, default=0) + 1:04d}"

    @staticmethod
    def _bug_row(row: dict) -> dict:
        out = dict(row)
        for f in BUG_JSON_FIELDS:
            out[f] = json.loads(row[f]) if row.get(f) else ([] if f == "steps_to_reproduce" else {})
        return out

    def insert_bug(self, bug: dict) -> str:
        bug = dict(bug)
        bug["bug_id"] = bug.get("bug_id") or self.next_bug_id()
        cols = [c for c in ("bug_id title description module version preconditions steps_to_reproduce expected_result "
                            "actual_result impact evidence reference reporter status assigned_to fixed_by date_opened "
                            "date_closed severity duplicate_of bugzilla_id").split()]
        values = []
        for c in cols:
            v = bug.get(c)
            values.append(json.dumps(v, ensure_ascii=False) if c in BUG_JSON_FIELDS else v)
        self._x(f"INSERT INTO bugs({','.join(cols)}) VALUES({','.join('?' * len(cols))})", tuple(values))
        return bug["bug_id"]

    def get_bug(self, bug_id: str) -> dict | None:
        rows = self._q("SELECT * FROM bugs WHERE bug_id=?", (bug_id,))
        return self._bug_row(rows[0]) if rows else None

    def update_bug(self, bug_id: str, **fields) -> None:
        if not fields:
            return
        sets, args = [], []
        for k, v in fields.items():
            sets.append(f"{k}=?")
            args.append(json.dumps(v, ensure_ascii=False) if k in BUG_JSON_FIELDS else v)
        self._x(f"UPDATE bugs SET {', '.join(sets)} WHERE bug_id=?", (*args, bug_id))

    def list_bugs(self, status: str | None = None, severity: str | None = None, search: str = "",
                  module: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM bugs WHERE 1=1", []
        for col, val in (("status", status), ("severity", severity), ("module", module)):
            if val:
                sql += f" AND {col}=?"
                args.append(val)
        if search:
            like = f"%{search}%"
            sql += (" AND (bug_id LIKE ? OR title LIKE ? OR description LIKE ? OR module LIKE ? OR actual_result LIKE ? "
                    "OR reference LIKE ? OR assigned_to LIKE ?)")
            args += [like] * 7
        return [self._bug_row(r) for r in self._q(sql + " ORDER BY bug_id DESC", tuple(args))]

    # ----------------------------------------------------------------- report history
    def add_report(self, report_type: str, ref_id: str, fmt: str, path: str) -> None:
        self._x("INSERT INTO reports(report_type,ref_id,fmt,path,created_at) VALUES(?,?,?,?,?)",
                (report_type, ref_id, fmt, path, now()))

    def list_reports(self) -> list[dict]:
        return self._q("SELECT * FROM reports ORDER BY id DESC")
