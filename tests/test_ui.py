"""Starts the Streamlit app headlessly (streamlit.testing) and opens every section."""
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from bugs import service as svc
from interface.app import SECTIONS
from storage.db import Database
from tests.test_reports import make_png
from tests.test_storage_bugs import draft_for, seed_run

APP = str(Path(__file__).resolve().parents[1] / "interface" / "app.py")


def open_section(name):
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["nav"] = name
    return at.run()


@pytest.mark.parametrize("section", list(SECTIONS))
def test_every_section_renders_on_empty_database(section):
    at = open_section(section)
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error


def test_every_section_renders_with_data(db):
    make_png()
    r = seed_run(db)
    db.set_executable("TC-001", [{"action": "navigate", "value": ""}, {"action": "assert_url", "value": "x"}], "READY", [])
    svc.confirm_new_bug(db, draft_for(db, r), r["id"])
    seed_run(db, run_id="RUN-2")
    for section in SECTIONS:
        at = open_section(section)
        assert not at.exception, (section, [e.value for e in at.exception])
        assert not at.error, (section, [e.value for e in at.error])


def test_requirements_sample_can_be_loaded_through_the_ui(db):
    at = open_section("Requirements")
    next(b for b in at.button if b.label.startswith("Load sample")).click()
    at.run()
    assert not at.exception and db.get_requirement("US-01")


def test_failure_review_shows_duplicate_warning_and_confirm_creates_bug(db):
    make_png()
    r1 = seed_run(db)
    svc.confirm_new_bug(db, draft_for(db, r1), r1["id"])
    seed_run(db, run_id="RUN-2")
    at = open_section("Execution Results")
    at.selectbox[0].select("RUN-2").run()
    assert any("Possible duplicates" in w.value for w in at.warning)
    assert len(db.list_bugs()) == 1                      # nothing merged or created automatically
    next(b for b in at.button if b.label.startswith("Confirm: create NEW")).click()
    at.run()
    assert len(db.list_bugs()) == 2


def test_app_works_without_logo_file(monkeypatch):
    import branding
    monkeypatch.setattr(branding, "LOGO_CANDIDATES", [])
    branding.logo_image.cache_clear()
    branding.logo_data_uri.cache_clear()
    try:
        at = open_section("Dashboard")
        assert not at.exception
    finally:
        branding.logo_image.cache_clear()
        branding.logo_data_uri.cache_clear()


def test_logo_is_loaded_and_cropped():
    import branding
    img = branding.logo_image()
    assert img is not None and img.size[0] == img.size[1] and img.getpixel((0, 0))[3] == 0
    assert branding.logo_data_uri(64).startswith("data:image/png;base64,")
