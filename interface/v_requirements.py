import json
from pathlib import Path

import pandas as pd
import streamlit as st

from config import BASE_DIR
from generator.generator import generate_with_report
from generator.llm_client import check_connection
from generator.validator import _SCHEMA_VALIDATOR, validate_feature

SAMPLE = BASE_DIR / "requirements" / "requirements.json"


def _parse_features(text: str) -> list[dict]:
    data = json.loads(text)
    features = data if isinstance(data, list) else [data]
    for f in features:
        errors = validate_feature(f)
        if errors:
            raise ValueError(f"{f.get('id', '?') if isinstance(f, dict) else '?'}: " + "; ".join(errors))
    return features


def requirements(db) -> None:
    st.write("A requirement is a user story / feature with **acceptance criteria**. Every generated test case must reference one.")
    upload = st.file_uploader("Upload requirements (JSON)", type="json")
    text = st.text_area("…or paste/edit requirements JSON", value=upload.getvalue().decode("utf-8") if upload else "", height=220,
                        placeholder='[{"id": "US-01", "title": "...", "acceptance_criteria": [{"id": "AC-01-1", "description": "..."}]}]')
    c1, c2 = st.columns(2)
    if c1.button("Save requirements") and text.strip():
        try:
            for f in _parse_features(text):
                db.upsert_requirement(f)
            st.success("Requirements saved.")
        except (ValueError, json.JSONDecodeError) as exc:
            st.error(f"Invalid requirements: {exc}")
    if c2.button("Load sample (SauceDemo login)") and SAMPLE.exists():
        for f in _parse_features(SAMPLE.read_text(encoding="utf-8")):
            db.upsert_requirement(f)
        st.success("Sample loaded.")

    with st.expander("Or add a requirement with a simple form"):
        with st.form("req_form"):
            rid = st.text_input("Story ID (e.g. US-02)")
            title = st.text_input("Title")
            story = st.text_area("User story")
            criteria = st.text_area("Acceptance criteria, one per line as  AC-02-1: description")
            if st.form_submit_button("Add"):
                acs = [{"id": l.split(":", 1)[0].strip(), "description": l.split(":", 1)[1].strip()}
                       for l in criteria.splitlines() if ":" in l]
                feature = {"id": rid.strip(), "title": title, "user_story": story, "acceptance_criteria": acs}
                errors = validate_feature(feature)
                if errors:
                    st.error("; ".join(errors))
                else:
                    db.upsert_requirement(feature)
                    st.success("Added.")

    st.subheader("Saved requirements")
    for f in db.list_requirements():
        with st.expander(f"{f['id']} — {f.get('title', '')} ({len(f['acceptance_criteria'])} acceptance criteria)"):
            st.json(f)
            if st.button("Delete", key=f"del_{f['id']}"):
                db.delete_requirement(f["id"])
                st.rerun()


def _cases_frame(cases: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([{k: (", ".join(v) if isinstance(v, list) else v) for k, v in c.items() if k != "test_data"} for c in cases])


def generation(db) -> None:
    features = db.list_requirements()
    if not features:
        st.info("Add requirements first.")
        return
    feature = st.selectbox("Requirement", features, format_func=lambda f: f"{f['id']} — {f.get('title', '')}")
    if st.button("Check Ollama"):
        ok, message = check_connection()
        (st.success if ok else st.error)(message)
    if st.button("Generate test cases", type="primary"):
        with st.spinner("Asking the local model… this can take a minute."):
            try:
                st.session_state["gen"] = (feature["id"], generate_with_report(feature))
            except Exception as exc:
                st.session_state.pop("gen", None)
                st.error(f"Generation failed: {exc}")
    gen = st.session_state.get("gen")
    if not gen or gen[0] != feature["id"]:
        return
    result = gen[1]
    st.caption(f"Attempts used: {result.attempts}")
    if result.report.ok:
        st.success(f"{len(result.test_cases)} valid test cases; every acceptance criterion is covered.")
    else:
        st.error("Validation problems — review before saving:")
    for e in result.report.errors:
        st.write("❌", e)
    if result.report.missing_criteria:
        st.write("⚠️ **Uncovered acceptance criteria:** " + ", ".join(result.report.missing_criteria))
    for w in result.report.warnings:
        st.write("ℹ️", w)
    st.write("Coverage (test cases per acceptance criterion):", result.report.coverage)
    if result.test_cases:
        st.dataframe(_cases_frame(result.test_cases), use_container_width=True)
        replace = st.checkbox("Replace existing test cases of this requirement", value=False)
        if st.button("Save test cases to project"):
            mapping = db.save_test_cases(feature["id"], result.test_cases, replace=replace)
            st.success("Saved." + (f" Renumbered to stay unique: {mapping}" if mapping else ""))


def test_cases(db) -> None:
    with st.expander("Import test cases from a JSON file"):
        up = st.file_uploader("Test cases JSON (list)", type="json", key="tc_up")
        feature_id = st.selectbox("Belongs to requirement", [f["id"] for f in db.list_requirements()] or ["US-01"])
        if up and st.button("Import"):
            try:
                cases = json.loads(up.getvalue().decode("utf-8"))
                bad = [e.message for c in cases for e in _SCHEMA_VALIDATOR.iter_errors(c)]
                if bad:
                    st.error("Invalid: " + "; ".join(bad[:5]))
                else:
                    st.success(f"Imported. Renumbered: {db.save_test_cases(feature_id, cases)}")
            except Exception as exc:
                st.error(f"Import failed: {exc}")
    cases = db.list_test_cases()
    if not cases:
        st.info("No test cases yet.")
        return
    rows = [{"ID": c["tc_id"], "Requirement": c["feature_id"], "AC": c["data"]["acceptance_criterion"], "Type": c["data"]["type"],
             "Technique": c["data"]["technique"], "Objective": c["data"]["objective"], "Executable": c["translation_status"]} for c in cases]
    df = pd.DataFrame(rows)
    f1, f2 = st.columns(2)
    types = f1.multiselect("Type", sorted(df["Type"].unique()))
    techs = f2.multiselect("Technique", sorted(df["Technique"].unique()))
    if types:
        df = df[df["Type"].isin(types)]
    if techs:
        df = df[df["Technique"].isin(techs)]
    st.dataframe(df, use_container_width=True, hide_index=True)

    chosen = st.selectbox("Open test case", [c["tc_id"] for c in cases])
    case = db.get_test_case(chosen)
    edited = st.text_area("Edit test case (JSON)", json.dumps(case["data"], indent=2, ensure_ascii=False), height=360, key=f"edit_{chosen}")
    c1, c2 = st.columns(2)
    if c1.button("Save changes"):
        try:
            data = json.loads(edited)
            problems = [e.message for e in _SCHEMA_VALIDATOR.iter_errors(data)]
            req = db.get_requirement(case["feature_id"])
            if not problems and data["id"] != chosen:
                problems.append("The id cannot be changed.")
            if not problems and req and data["acceptance_criterion"] not in [a["id"] for a in req["acceptance_criteria"]]:
                problems.append("Unknown acceptance criterion for this requirement.")
            if problems:
                st.error("; ".join(problems))
            else:
                db.update_test_case(chosen, data)
                st.success("Saved. Executable steps were reset; translate again on the execution page.")
        except json.JSONDecodeError as exc:
            st.error(f"Not valid JSON: {exc}")
    if c2.button("Delete test case"):
        db.delete_test_case(chosen)
        st.rerun()
