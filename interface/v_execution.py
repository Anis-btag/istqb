import json
import webbrowser
from pathlib import Path

import pandas as pd
import streamlit as st

from bugs import service as bugsvc
from interface import theme
from config import BASE_DIR, reports_dir, resolve_data_path
from execution.actions import validate_actions
from execution.models import ExecutableTest
from execution.profile import SiteProfile
from execution.runner import BROWSERS, SCREENSHOT_MODES, RunConfig
from execution.service import run_in_subprocess
from execution.translator import translate_test_case
from generator.llm_client import ask_llm
from reports import html_report, pdf_report
from storage.db import Database

DEFAULT_PROFILE = (BASE_DIR / "samples" / "demo_profile.json")


def _profile_text(db) -> str:
    saved = db.get_setting("site_profile")
    return saved or DEFAULT_PROFILE.read_text(encoding="utf-8")


def execution(db) -> None:
    cases = db.list_test_cases()
    if not cases:
        st.info("Generate or import test cases first.")
        return

    st.subheader("1. Target website")
    profile_text = st.text_area("Site profile (JSON): maps wording in test steps to this website's elements and pages",
                                _profile_text(db), height=240)
    try:
        profile = SiteProfile.from_dict(json.loads(profile_text))
    except Exception as exc:
        st.error(f"Profile is not valid JSON: {exc}")
        return
    url = st.text_input("Website URL", db.get_setting("site_url", profile.base_url or "https://"))
    c = st.columns(4)
    browser = c[0].selectbox("Browser", BROWSERS)
    headless = c[1].checkbox("Headless (no window)", True)
    timeout = c[2].number_input("Timeout per step (ms)", 1000, 120000, 10000, 1000)
    slow = c[3].number_input("Slow motion (ms)", 0, 2000, 0, 100)
    c = st.columns(3)
    shots = c[0].selectbox("Screenshots", SCREENSHOT_MODES)
    width = c[1].number_input("Viewport width", 320, 3840, 1280)
    height = c[2].number_input("Viewport height", 240, 2160, 720)
    with st.expander("Authentication (names of environment variables from your .env, never the secrets)"):
        auth_u = st.text_input("HTTP basic-auth username variable", "")
        auth_p = st.text_input("HTTP basic-auth password variable", "")
        state = st.text_input("Saved login session file (Playwright storage state, optional)", "")
        st.caption("For login forms use `{{env:MY_USER}}` / `{{env:MY_PASSWORD}}` as test-data values; the real values are read from `.env` at run time.")
    allow_destructive = st.checkbox("⚠️ I am authorised to run destructive / state-changing steps (delete, pay, register…) on this website", False)
    if st.button("Save website settings"):
        db.set_setting("site_url", url)
        db.set_setting("site_profile", profile_text)
        st.success("Saved.")

    st.subheader("2. Translate test cases into executable steps")
    st.caption("Steps that cannot be translated reliably are BLOCKED; uncertain ones need your review. Nothing is guessed.")
    use_llm = st.checkbox("Let the LLM try steps the rules cannot translate (result always needs review)", False)
    if st.button("Translate all test cases"):
        for c_ in cases:
            res = translate_test_case(c_["data"], profile, ask_llm if use_llm else None)
            db.set_executable(c_["tc_id"], res.actions, res.status, res.notes, approved=False)
        st.rerun()
    cases = db.list_test_cases()
    st.dataframe(pd.DataFrame([{"ID": c_["tc_id"], "Objective": c_["data"]["objective"], "Translation": {"READY": "🟢 READY", "REVIEW": "🟡 REVIEW", "BLOCKED": "⛔ BLOCKED"}.get(c_["translation_status"], "⚪ " + c_["translation_status"]),
                                "Approved": c_["approved"], "Notes": " | ".join(c_["translation_notes"])} for c_ in cases]),
                 use_container_width=True, hide_index=True)

    chosen = st.selectbox("Review / edit executable steps of", [c_["tc_id"] for c_ in cases])
    case = db.get_test_case(chosen)
    st.write("**Manual steps:** " + " → ".join(case["data"]["steps"]))
    for note in case["translation_notes"]:
        st.warning(note)
    text = st.text_area("Executable steps (JSON)", json.dumps(case["executable"] or [], indent=2, ensure_ascii=False), height=280, key=f"ex_{chosen}")
    c1, c2 = st.columns(2)
    if c1.button("Save steps and approve for execution"):
        try:
            actions = json.loads(text)
            problems = validate_actions(actions)
            if problems:
                st.error("; ".join(problems))
            else:
                db.set_executable(chosen, actions, "REVIEW", case["translation_notes"], approved=True)
                st.success("Saved and approved by you.")
        except json.JSONDecodeError as exc:
            st.error(f"Not valid JSON: {exc}")
    if case["translation_status"] == "REVIEW" and not case["approved"] and c2.button("Approve as translated"):
        db.set_executable(chosen, case["executable"], "REVIEW", case["translation_notes"], approved=True)
        st.rerun()

    st.subheader("3. Run")
    runnable = [c_["tc_id"] for c_ in cases if c_["translation_status"] in ("READY", "REVIEW")]
    selected = st.multiselect("Test cases to run", [c_["tc_id"] for c_ in cases], default=runnable)
    st.caption("BLOCKED / unapproved tests that you select are recorded as BLOCKED, not skipped silently.")
    if st.button("▶ Run tests", type="primary", disabled=not selected or not url.startswith("http")):
        tests = []
        for c_ in cases:
            if c_["tc_id"] in selected:
                tests.append(ExecutableTest(c_["tc_id"], c_["data"]["objective"], c_["data"]["expected_result"], c_["executable"] or [],
                                            c_["translation_status"] if c_["translation_status"] != "NONE" else "BLOCKED",
                                            c_["approved"], c_["translation_notes"] or ["Not translated yet."], c_["data"]["steps"]))
        cfg = RunConfig(website_url=url, project_name=db.get_setting("project_name", "ISTQB Project"), browser=browser, headless=headless,
                        timeout_ms=int(timeout), slow_mo_ms=int(slow), viewport_width=int(width), viewport_height=int(height),
                        screenshots=shots, allow_destructive=allow_destructive, allowed_domains=profile.allowed_domains,
                        http_auth_user_env=auth_u, http_auth_pass_env=auth_p, storage_state_path=state)
        bar, label = st.progress(0.0), st.empty()

        def progress(done, total, tc_id, status):
            bar.progress(done / total)
            label.write(f"{done}/{total} — {tc_id}: {status}")

        try:
            run = run_in_subprocess(cfg, tests, progress)
            db.save_run(run.to_dict())
            st.session_state["run_id"] = run.run_id
            st.success(f"Run {run.run_id} finished: {run.count('PASS')} passed, {run.count('FAIL')} failed, "
                       f"{run.count('BLOCKED')} blocked, {run.count('ERROR')} errors. Open **Execution Results**.")
        except Exception as exc:
            st.error(f"Execution failed: {exc}")


def _open_in_browser(path: Path) -> None:
    webbrowser.open(path.as_uri())


def results(db: Database) -> None:
    runs = db.list_runs()
    if not runs:
        st.info("No runs yet.")
        return
    ids = [r["run_id"] for r in runs]
    default = ids.index(st.session_state["run_id"]) if st.session_state.get("run_id") in ids else 0
    run_id = st.selectbox("Run", ids, index=default)
    run = db.get_run(run_id)
    c = st.columns(6)
    for col, (label, key) in zip(c, [("Total", "total"), ("Passed", "passed"), ("Failed", "failed"), ("Blocked", "blocked"), ("Errors", "errors")]):
        col.metric(label, run[key])
    c[5].metric("Duration", f"{run['duration_s']} s")
    st.write(f"**Website:** {run['website_url']} — **Browser:** {run['browser']} — **Started:** {run['started_at']}")
    with st.expander("Environment"):
        st.json(run["environment"])

    rows = db.get_results(run_id)
    st.dataframe(pd.DataFrame([{"ID": r["tc_id"], "Status": theme.with_icon(r["status"]), "Duration (s)": r["duration_s"],
                                "Failed step / reason": r["failed_step"] or r["blocked_reason"], "Review": r["review_status"]} for r in rows]),
                 use_container_width=True, hide_index=True)
    for r in rows:
        icon = {"PASS": "✅", "FAIL": "❌", "BLOCKED": "⛔", "ERROR": "⚠️"}[r["status"]]
        with st.expander(f"{icon} {r['tc_id']} — {r['status']}"):
            if r["status"] == "BLOCKED":
                st.write(r["blocked_reason"])
            elif r["status"] != "PASS":
                st.write(f"**Failed step #{r['failed_step_index']}:** {r['failed_step']}")
                st.write(f"**Expected:** {r['expected']}")
                st.write(f"**Actual:** {r['actual']}")
                st.write(f"**URL:** {r['url']}")
            if r["screenshot"] and resolve_data_path(r["screenshot"]).exists():
                st.image(str(resolve_data_path(r["screenshot"])))
            st.dataframe(pd.DataFrame(r["steps_log"]), use_container_width=True, hide_index=True) if r["steps_log"] else None
            if r["console_log"]:
                st.code("\n".join(r["console_log"]))

    st.subheader("Reports")
    page = html_report.render_run_report(db, run_id)
    c = st.columns(4)
    if c[0].button("Open Report (in browser)"):
        path = html_report.save_html(db, "run", run_id, page)
        _open_in_browser(path)
        st.success(f"Opened {path}")
    c[1].download_button("Download HTML", page, f"report_{run_id}.html", "text/html")
    if c[2].button("Create PDF"):
        st.session_state["pdf_path"] = str(pdf_report.run_report_pdf(db, run_id))
        pdf_report.register_pdf(db, "run", run_id, Path(st.session_state["pdf_path"]))
    if st.session_state.get("pdf_path") and run_id in st.session_state["pdf_path"]:
        c[3].download_button("Download PDF", Path(st.session_state["pdf_path"]).read_bytes(), f"report_{run_id}.pdf", "application/pdf")
    with st.expander("Preview report here"):
        st.components.v1.html(page, height=700, scrolling=True)

    st.subheader("Failure review")
    st.caption("A failed test is only a *candidate* bug. Review each one, then confirm it, link it to an existing bug, or dismiss it.")
    pending = [r for r in rows if r["review_status"] == "pending"]
    if not pending:
        st.write("No failures waiting for review in this run.")
    for r in pending:
        _review(db, run, r)


def _review(db: Database, run: dict, r: dict) -> None:
    tc = db.get_test_case(r["tc_id"])
    if tc is None:
        st.warning(f"{r['tc_id']} no longer exists; cannot build a bug report.")
        return
    settings = {"tester": db.get_setting("tester"), "app_version": db.get_setting("app_version")}
    draft = bugsvc.build_bug_draft(r, tc["data"], db.get_requirement(tc["feature_id"]), run, settings)
    with st.expander(f"Review {r['tc_id']} ({r['status']})", expanded=True):
        k = f"rev{r['id']}"
        draft["title"] = st.text_input("Title", draft["title"], key=k + "t")
        draft["description"] = st.text_area("Description", draft["description"], key=k + "d")
        c = st.columns(3)
        draft["module"] = c[0].text_input("Module", draft["module"], key=k + "m")
        draft["version"] = c[1].text_input("Version", draft["version"], key=k + "v")
        draft["severity"] = c[2].selectbox("Severity", ["Low", "Minor", "Major", "Critical"],
                                           ["Low", "Minor", "Major", "Critical"].index(draft["severity"]), key=k + "s",
                                           help=f"Suggestion: {draft['severity_reason']}")
        draft["impact"] = st.text_area("Impact", draft["impact"], key=k + "i")
        draft["reporter"] = st.text_input("Reporter", draft["reporter"], key=k + "r")
        dups = bugsvc.find_duplicates(db, draft)
        if dups:
            st.warning("Possible duplicates (you decide):")
            for d in dups:
                cols = st.columns([4, 1])
                cols[0].write(f"**{d.bug_id}** {d.title} — {d.status} — similarity {d.score:.0%} ({', '.join(d.reasons)})")
                if cols[1].button("Same bug: link", key=f"{k}link{d.bug_id}"):
                    bugsvc.link_to_existing(db, d.bug_id, r)
                    st.rerun()
        c = st.columns(2)
        if c[0].button("Confirm: create NEW bug report", key=k + "new"):
            try:
                st.success(f"Created {bugsvc.confirm_new_bug(db, draft, r['id'])}")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        if c[1].button("Not a software bug (dismiss)", key=k + "no"):
            bugsvc.dismiss_failure(db, r["id"])
            st.rerun()
