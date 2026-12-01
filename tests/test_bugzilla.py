import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from bugs.bugzilla import BugzillaClient, BugzillaError

BUG = {"title": "T", "description": "D", "preconditions": "P", "steps_to_reproduce": ["1. a", "2. b"], "expected_result": "E",
       "actual_result": "A", "impact": "I", "reference": {"test_case": "TC-001"}, "severity": "Major", "version": "1.0"}


@pytest.fixture
def server():
    seen = {}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["path"], seen["key"] = self.path, self.headers.get("X-BUGZILLA-API-KEY")
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            code = 401 if seen["key"] != "good" else 200
            self.send_response(code); self.end_headers()
            self.wfile.write(json.dumps({"id": 4711} if code == 200 else {"error": True}).encode())

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", seen
    srv.shutdown()


def test_submit_sends_expected_payload(server):
    url, seen = server
    assert BugzillaClient(url, "good", "Prod", "Comp").submit(BUG) == "4711"
    assert seen["path"] == "/rest/bug" and seen["body"]["severity"] == "major" and seen["body"]["summary"] == "T"
    assert "Steps to reproduce" in seen["body"]["description"]


def test_rejected_key_raises(server):
    with pytest.raises(BugzillaError, match="401"):
        BugzillaClient(server[0], "bad", "Prod", "Comp").submit(BUG)


def test_unconfigured_and_unreachable(monkeypatch):
    for v in ("BUGZILLA_URL", "BUGZILLA_API_KEY", "BUGZILLA_PRODUCT", "BUGZILLA_COMPONENT"):
        monkeypatch.delenv(v, raising=False)
    assert not BugzillaClient().configured
    with pytest.raises(BugzillaError, match="not configured"):
        BugzillaClient().submit(BUG)
    with pytest.raises(BugzillaError):
        BugzillaClient("http://127.0.0.1:9", "k", "P", "C", timeout=2).submit(BUG)
