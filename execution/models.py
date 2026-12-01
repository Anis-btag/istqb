from __future__ import annotations

from dataclasses import asdict, dataclass, field

PASS, FAIL, BLOCKED, ERROR = "PASS", "FAIL", "BLOCKED", "ERROR"
STATUSES = (PASS, FAIL, BLOCKED, ERROR)


@dataclass
class ExecutableTest:
    """A test case plus its executable steps, as handed to the runner."""
    tc_id: str
    objective: str
    expected_result: str
    actions: list[dict]
    translation_status: str = "READY"      # READY | REVIEW | BLOCKED
    approved: bool = False                 # tester approved a REVIEW translation
    notes: list[str] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)  # original natural-language steps


@dataclass
class CaseResult:
    tc_id: str
    status: str
    duration_s: float = 0.0
    started_at: str = ""
    steps_log: list[dict] = field(default_factory=list)
    failed_step_index: int | None = None   # 1-based index in the executable steps
    failed_step: str = ""
    expected: str = ""
    actual: str = ""
    error: str = ""
    url: str = ""
    screenshot: str = ""                   # path relative to the data directory
    console_log: list[str] = field(default_factory=list)
    blocked_reason: str = ""


@dataclass
class RunResult:
    run_id: str
    project_name: str
    website_url: str
    started_at: str
    finished_at: str = ""
    duration_s: float = 0.0
    browser: str = ""
    environment: dict = field(default_factory=dict)
    config: dict = field(default_factory=dict)   # never contains secrets
    results: list[CaseResult] = field(default_factory=list)

    def count(self, status: str) -> int:
        return sum(1 for r in self.results if r.status == status)

    def to_dict(self) -> dict:
        return asdict(self)
