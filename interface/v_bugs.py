from pathlib import Path

import pandas as pd
import streamlit as st

from bugs import service as bugsvc
from interface import theme
from bugs.bugzilla import BugzillaClient, BugzillaError
from config import get_data_dir, resolve_data_path
from reports import html_report, pdf_report
from storage.db import BUG_STATUSES, SEVERITIES


def bugs(db) -> None:
    c = st.columns(4)
    search = c[0].text_input("Search")
    status = c[1].selectbox("Status", [""] + BUG_STATUSES)
    severity = c[2].selectbox("Severity", [""] + SEVERITIES)
    module = c[3].selectbox("Module", [""] + sorted({b["module"] for b in db.list_bugs() if b["module"]}))
    found = db.list_bugs(status or None, severity or None, search, module or None)
    if not found:
        st.info("No bug reports match. Confirm failures on the **Execution Results** page to create them.")
        return
    st.dataframe(pd.DataFrame([{"ID": b["bug_id"], "Title": b["title"], "Module": b["module"], "Severity": theme.SEV_ICON[b["severity"]] + " " + b["severity"],
                                "Status": b["status"], "Assigned": b["assigned_to"], "Opened": b["date_opened"]} for b in found]),
                 use_container_width=True, hide_index=True)
    st.download_button("Export list as HTML", html_report.render_bug_list(found), "bug_list.html", "text/html")

    bug_id = st.selectbox("Open bug", [b["bug_id"] for b in found])
    bug = db.get_bug(bug_id)
    st.markdown(f"### {bug['bug_id']} — {bug['title']}")
    st.write(f"**Description:** {bug['description']}")
    st.write(f"**Module:** {bug['module']} | **Version:** {bug['version']} | **Severity:** {bug['severity']} | **Status:** {bug['status']}")
    st.write(f"**Preconditions:** {bug['preconditions']}")
    st.write("**Steps to reproduce:**")
    for s in bug["steps_to_reproduce"]:
        st.write("- " + s)
    st.write(f"**Expected:** {bug['expected_result']}")
    st.write(f"**Actual:** {bug['actual_result']}")
    st.write(f"**Impact:** {bug['impact']}")
    st.write("**Reference:**", bug["reference"])
    st.write(f"**Reporter:** {bug['reporter']} | **Opened:** {bug['date_opened']} | **Closed:** {bug['date_closed']}"
             + (f" | **Duplicate of:** {bug['duplicate_of']}" if bug["duplicate_of"] else "")
             + (f" | **Bugzilla #:** {bug['bugzilla_id']}" if bug["bugzilla_id"] else ""))
    for rel in bug["evidence"].get("screenshots", []):
        path = resolve_data_path(rel)
        if path.exists():
            st.image(str(path), caption=rel)
            st.download_button("Download screenshot", path.read_bytes(), path.name, "image/png", key=f"dl_{bug_id}_{rel}")
    if bug["evidence"].get("errors"):
        st.code("\n".join(bug["evidence"]["errors"]))

    st.subheader("Update")
    with st.form(f"upd_{bug_id}"):
        c = st.columns(4)
        new_status = c[0].selectbox("Status", BUG_STATUSES, BUG_STATUSES.index(bug["status"]))
        new_sev = c[1].selectbox("Severity", SEVERITIES, SEVERITIES.index(bug["severity"]))
        assigned = c[2].text_input("Assigned developer", bug["assigned_to"])
        fixed = c[3].text_input("Fixed by", bug["fixed_by"])
        if st.form_submit_button("Save"):
            bugsvc.update_status(db, bug_id, new_status, severity=new_sev, assigned_to=assigned, fixed_by=fixed)
            st.rerun()
    others = [b["bug_id"] for b in db.list_bugs() if b["bug_id"] != bug_id]
    if others:
        c = st.columns([3, 1])
        original = c[0].selectbox("This bug is a duplicate of…", others, key="dupof")
        if c[1].button("Mark as Duplicate"):
            bugsvc.mark_duplicate(db, bug_id, original)
            st.rerun()

    st.subheader("Export")
    c = st.columns(4)
    page = html_report.render_bug_report(bug)
    c[0].download_button("Download HTML", page, f"{bug_id}.html", "text/html")
    if c[1].button("Create PDF"):
        out = pdf_report.bug_report_pdf(db, bug)
        pdf_report.register_pdf(db, "bug", bug_id, out)
        st.session_state["bug_pdf"] = (bug_id, str(out))
    if st.session_state.get("bug_pdf", ("",))[0] == bug_id:
        c[2].download_button("Download PDF", Path(st.session_state["bug_pdf"][1]).read_bytes(), f"{bug_id}.pdf", "application/pdf")
    client = BugzillaClient()
    if c[3].button("Submit to Bugzilla", disabled=not client.configured or bool(bug["bugzilla_id"])):
        try:
            db.update_bug(bug_id, bugzilla_id=client.submit(bug))
            st.rerun()
        except BugzillaError as exc:
            st.error(str(exc))
    if not client.configured:
        st.caption("Bugzilla is optional and not configured.")
    with st.expander("Preview"):
        st.components.v1.html(page, height=700, scrolling=True)


def history(db) -> None:
    reports = db.list_reports()
    if not reports:
        st.info("Reports you open or export appear here.")
        return
    st.dataframe(pd.DataFrame(reports), use_container_width=True, hide_index=True)
    labels = {r["id"]: f"{r['created_at']} — {r['report_type']} {r['ref_id']} ({r['fmt']})" for r in reports}
    chosen = st.selectbox("Open report", list(labels), format_func=labels.get)
    report = next(r for r in reports if r["id"] == chosen)
    path = get_data_dir() / report["path"]
    if not path.exists():
        st.error("The report file no longer exists.")
        return
    mime = "text/html" if report["fmt"] == "html" else "application/pdf"
    st.download_button("Download", path.read_bytes(), path.name, mime)
    if report["fmt"] == "html":
        st.components.v1.html(path.read_text(encoding="utf-8"), height=700, scrolling=True)
