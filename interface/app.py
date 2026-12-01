"""Streamlit entry point:  streamlit run interface/app.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402

from config import setup_logging  # noqa: E402
from branding import APP_NAME, logo_image  # noqa: E402
from interface import theme, v_bugs, v_execution, v_home, v_requirements  # noqa: E402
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
    st.set_page_config(page_title=f"{APP_NAME} - AI test automation", page_icon=logo_image() or "🧪", layout="wide")
    setup_logging()
    theme.apply_theme()
    db = Database()
    from storage.maintenance import ensure_indexes
    ensure_indexes(db)
    theme.sidebar_brand(db.get_setting("project_name", "ISTQB Project"))
    choice = st.sidebar.radio("Navigation", list(SECTIONS), key="nav", label_visibility="collapsed",
                              format_func=lambda name: f"{theme.NAV_ICONS[name]}  {name}")
    st.sidebar.markdown("---")
    st.sidebar.caption("Local AI · Playwright · ISTQB")
    theme.page_header(choice)
    try:
        SECTIONS[choice](db)
    except Exception as exc:  # last-resort guard so the UI never shows a raw crash page
        st.error(f"Unexpected error: {exc}")
        st.exception(exc)


main()
