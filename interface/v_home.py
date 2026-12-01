import os

import streamlit as st

from interface import theme

from bugs.bugzilla import BugzillaClient
from config import get_data_dir, get_db_path
from generator.llm_client import HOST, MODEL, check_connection


def dashboard(db) -> None:
    runs, bugs = db.list_runs(), db.list_bugs()
    theme.stat_cards([
        ("Requirements", len(db.list_requirements()), "📋", "#BC3F05"),
        ("Test cases", len(db.list_test_cases()), "🧪", "#2563eb"),
        ("Runs", len(runs), "🚀", "#7c3aed"),
        ("Open bugs", sum(b["status"] in ("Open", "In Progress", "Reopened") for b in bugs), "🐞", "#dc2626"),
        ("To review", len(db.list_failures("pending")), "🔎", "#d97706"),
    ])
    if runs:
        last = runs[0]
        st.subheader(f"Last run: {last['run_id']}")
        st.write(f"{last['website_url']} · {last['started_at']} · {last['duration_s']} s · {last['browser']}")
        theme.status_bar({"PASS": last["passed"], "FAIL": last["failed"], "BLOCKED": last["blocked"], "ERROR": last["errors"]})
    else:
        st.info("No test run yet. Follow the steps below to start.")
    st.subheader("How TestIT works")
    theme.steps_row([("Requirements", "Add user stories and acceptance criteria"), ("Generate", "The local AI writes ISTQB test cases"),
                     ("Review", "Edit or delete test cases"), ("Run", "A browser robot tests the website"),
                     ("Review failures", "You decide what is a real bug"), ("Report", "Export bug and test reports")])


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
