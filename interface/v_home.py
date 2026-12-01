import os

import streamlit as st

from bugs.bugzilla import BugzillaClient
from config import get_data_dir, get_db_path
from generator.llm_client import HOST, MODEL, check_connection


def dashboard(db) -> None:
    runs, bugs = db.list_runs(), db.list_bugs()
    cols = st.columns(5)
    cols[0].metric("Requirements", len(db.list_requirements()))
    cols[1].metric("Test cases", len(db.list_test_cases()))
    cols[2].metric("Runs", len(runs))
    cols[3].metric("Open bugs", sum(b["status"] in ("Open", "In Progress", "Reopened") for b in bugs))
    cols[4].metric("Failures to review", len(db.list_failures("pending")))
    if runs:
        last = runs[0]
        st.subheader(f"Last run: {last['run_id']}")
        st.write(f"{last['website_url']} — {last['started_at']} — {last['duration_s']} s")
        c = st.columns(5)
        for col, (label, key) in zip(c, [("Total", "total"), ("Passed", "passed"), ("Failed", "failed"), ("Blocked", "blocked"), ("Errors", "errors")]):
            col.metric(label, last[key])
    else:
        st.info("No test run yet. Start with **Requirements → Test Case Generation → Website Test Execution**.")
    st.markdown("**Workflow:** 1 Requirements → 2 Generate test cases → 3 Review/edit → 4 Translate & run on a website → "
                "5 Review failures → 6 Confirm bug reports → 7 Export reports.")


def settings(db) -> None:
    st.subheader("Project")
    with st.form("project"):
        name = st.text_input("Project name", db.get_setting("project_name", "ISTQB Project"))
        tester = st.text_input("Tester name / ID (bug reporter)", db.get_setting("tester", ""))
        version = st.text_input("Application version under test", db.get_setting("app_version", ""))
        if st.form_submit_button("Save"):
            db.set_setting("project_name", name)
            db.set_setting("tester", tester)
            db.set_setting("app_version", version)
            st.success("Saved.")
    st.subheader("Ollama / model")
    st.write(f"Host: `{HOST}` — Model: `{MODEL}` (change in the `.env` file, then restart the app)")
    if st.button("Test Ollama connection"):
        ok, message = check_connection()
        (st.success if ok else st.error)(message)
    st.subheader("Bugzilla (optional)")
    st.write("Configured." if BugzillaClient().configured else "Not configured. Set BUGZILLA_URL, BUGZILLA_API_KEY, BUGZILLA_PRODUCT, BUGZILLA_COMPONENT in `.env`.")
    st.subheader("Storage and secrets")
    st.write(f"Database: `{get_db_path()}`  \nData folder: `{get_data_dir()}`")
    st.info("Passwords and API keys are never stored in the database. Put them in `.env` and reference them in test "
            "steps as `{{env:VARIABLE_NAME}}`; browser HTTP-auth uses the variable *names* you enter on the execution page.")
    st.caption("Browser binary override: BROWSER_EXECUTABLE_PATH=" + (os.getenv("BROWSER_EXECUTABLE_PATH") or "(default Playwright browser)"))
