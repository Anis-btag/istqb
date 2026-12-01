"""Optional Bugzilla (REST API) submission. Not used unless configured in .env."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

SEVERITY_MAP = {"Low": "trivial", "Minor": "minor", "Major": "major", "Critical": "critical"}


class BugzillaError(Exception):
    pass


class BugzillaClient:
    def __init__(self, url: str | None = None, api_key: str | None = None, product: str | None = None,
                 component: str | None = None, version: str | None = None, timeout: int = 20):
        self.url = (url or os.getenv("BUGZILLA_URL", "")).rstrip("/")
        self.api_key = api_key or os.getenv("BUGZILLA_API_KEY", "")
        self.product = product or os.getenv("BUGZILLA_PRODUCT", "")
        self.component = component or os.getenv("BUGZILLA_COMPONENT", "")
        self.version = version or os.getenv("BUGZILLA_VERSION", "unspecified")
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.url and self.api_key and self.product and self.component)

    def to_payload(self, bug: dict) -> dict:
        steps = "\n".join(bug.get("steps_to_reproduce", []))
        comment = (f"{bug['description']}\n\nPreconditions: {bug.get('preconditions', '')}\n\nSteps to reproduce:\n{steps}\n\n"
                   f"Expected result: {bug['expected_result']}\nActual result: {bug['actual_result']}\n\n"
                   f"Impact: {bug.get('impact', '')}\nReference: {json.dumps(bug.get('reference', {}))}")
        return {"product": self.product, "component": self.component, "version": bug.get("version") or self.version,
                "summary": bug["title"], "description": comment, "op_sys": "All", "platform": "All",
                "severity": SEVERITY_MAP.get(bug["severity"], "normal"), "priority": "P3"}

    def submit(self, bug: dict) -> str:
        if not self.configured:
            raise BugzillaError("Bugzilla is not configured (set BUGZILLA_* variables in .env).")
        request = urllib.request.Request(
            f"{self.url}/rest/bug", data=json.dumps(self.to_payload(bug)).encode(), method="POST",
            headers={"Content-Type": "application/json", "X-BUGZILLA-API-KEY": self.api_key})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return str(json.loads(response.read())["id"])
        except urllib.error.HTTPError as exc:
            raise BugzillaError(f"Bugzilla rejected the report (HTTP {exc.code}): {exc.read()[:300]!r}") from exc
        except (urllib.error.URLError, KeyError, ValueError) as exc:
            raise BugzillaError(f"Could not submit to Bugzilla: {exc}") from exc
