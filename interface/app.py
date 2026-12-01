"""Streamlit entry point:  streamlit run interface/app.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402

from config import setup_logging  # noqa: E402
from interface import v_bugs, v_execution, v_home, v_requirements  # noqa: E402
from storage.db import Database  # noqa: E402

SECTIONS = {
    "Dashboard": v_home.dashboard,
    "Requirements": v_requirements.requirements,
    "Test Case Generation": v_requirements.generation,
    "Generated Test Cases": v_requirements.test_cases,
    "Website Test Execution": v_execution.execution,
    "Execution Results": v_execution.results,
    "Bug Reports": v_bugs.bugs,
    "Report History": v_bugs.history,
    "Settings": v_home.settings,
}


def main() -> None:
    st.set_page_config(page_title="ISTQB AI Test Tool", page_icon="🧪", layout="wide")
    setup_logging()
    db = Database()
    st.sidebar.title("🧪 ISTQB AI Test Tool")
    st.sidebar.caption(db.get_setting("project_name", "ISTQB Project"))
    choice = st.sidebar.radio("Navigation", list(SECTIONS), key="nav")
    st.title(choice)
    try:
        SECTIONS[choice](db)
    except Exception as exc:  # last-resort guard so the UI never shows a raw crash page
        st.error(f"Unexpected error: {exc}")
        st.exception(exc)


main()
