import functools
import http.server
import json
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from storage.db import Database  # noqa: E402


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    """Every test gets its own empty data directory + database."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("DB_PATH", raising=False)
    return tmp_path / "data"


@pytest.fixture
def db(data_dir):
    return Database()


@pytest.fixture(scope="session")
def demo_url():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "demo_site"))
    handler.log_message = lambda *a, **k: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/index.html"
    server.shutdown()


@pytest.fixture(scope="session")
def browser_available():
    """Skips browser tests with an explicit 'UNAVAILABLE' reason if no browser can be launched."""
    try:
        from execution.runner import RunConfig
        from playwright.sync_api import sync_playwright
        cfg = RunConfig(website_url="http://127.0.0.1")
        with sync_playwright() as pw:
            kwargs = {"headless": True}
            if cfg.executable_path:
                kwargs["executable_path"] = cfg.executable_path
            if cfg.launch_args:
                kwargs["args"] = cfg.launch_args
            pw.chromium.launch(**kwargs).close()
    except Exception as exc:
        pytest.skip(f"BROWSER UNAVAILABLE - browser tests NOT executed: {str(exc).splitlines()[0]}")


@pytest.fixture(scope="session")
def ollama_available():
    from generator.llm_client import check_connection
    ok, message = check_connection()
    if not ok:
        pytest.skip(f"OLLAMA UNAVAILABLE - LLM tests NOT executed: {message}")
    return message


def pytest_terminal_summary(terminalreporter):
    skipped = [r for r in terminalreporter.stats.get("skipped", []) if "UNAVAILABLE" in str(r.longrepr)]
    if skipped:
        terminalreporter.section("TESTS THAT COULD NOT RUN (environment limitation)", sep="!", red=True)
        for reason in sorted({str(r.longrepr[2]) for r in skipped}):
            terminalreporter.write_line(reason)
        terminalreporter.write_line(f"{len(skipped)} test(s) were skipped. They are NOT reported as passed.")


# ------------------------------------------------------------------ helpers
FEATURE = {
    "id": "US-01", "title": "User login",
    "acceptance_criteria": [{"id": "AC-01-1", "description": "valid login"}, {"id": "AC-01-2", "description": "empty username"}],
}


def make_tc(i=1, ac="AC-01-1", **over):
    tc = {"id": f"TC-{i:03d}", "user_story": "US-01", "objective": "Verify login", "preconditions": "The user is on the login page.",
          "test_data": {"username": "standard_user", "password": "secret_sauce"},
          "steps": ["Enter the username.", "Enter the password.", "Click the Login button."],
          "expected_result": "The products page is displayed.", "type": "positive",
          "technique": "equivalence partitioning", "acceptance_criterion": ac}
    tc.update(over)
    return tc


@pytest.fixture
def feature():
    return json.loads(json.dumps(FEATURE))
