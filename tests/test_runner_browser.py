"""Real browser tests (Playwright + the bundled demo website)."""
import pytest

from config import resolve_data_path
from execution.models import BLOCKED, ERROR, FAIL, PASS, ExecutableTest
from execution.runner import ExecutionRunner, RunConfig
from execution.service import run_in_subprocess

pytestmark = pytest.mark.usefixtures("browser_available")

LOGIN = [
    {"action": "navigate", "value": "", "description": "Open start page"},
    {"action": "fill", "target": "field=username", "value": "standard_user", "description": "Enter the username"},
    {"action": "fill", "target": "field=password", "value": "secret_sauce", "description": "Enter the password"},
    {"action": "click", "target": "button=Login", "description": "Click Login"},
]


def T(tc_id, actions, **kw):
    return ExecutableTest(tc_id, "objective", kw.pop("expected", "expected result"), actions, **kw)


def run(demo_url, tests, **cfg):
    cfg.setdefault("timeout_ms", 2500)
    return ExecutionRunner(RunConfig(website_url=demo_url, **cfg)).run(tests)


def result(run_, tc_id):
    return next(r for r in run_.results if r.tc_id == tc_id)


def test_pass_with_navigation_screenshot_and_metadata(demo_url):
    t = T("TC-001", LOGIN + [{"action": "assert_url", "value": "inventory.html"}, {"action": "assert_text", "value": "Products"},
                             {"action": "assert_visible", "target": "css=[data-test=product-sort-container]"}])
    r = run(demo_url, [t], screenshots="every_test")
    res = result(r, "TC-001")
    assert res.status == PASS and res.duration_s > 0 and res.started_at
    assert resolve_data_path(res.screenshot).exists() and res.screenshot.endswith(".png")
    assert all(s["status"] == "passed" for s in res.steps_log)
    assert r.environment["browser"].startswith("chromium") and r.environment["os"] and r.environment["playwright"]
    assert r.duration_s > 0 and r.finished_at


def test_fail_collects_failure_evidence(demo_url):
    t = T("TC-002", LOGIN + [{"action": "assert_text", "value": "Cart is empty", "description": "Verify cart text"}],
          expected="Cart is empty is shown")
    res = result(run(demo_url, [t]), "TC-002")
    assert res.status == FAIL
    assert res.failed_step_index == 5 and "Verify cart text" in res.failed_step
    assert "Cart is empty" in res.expected and "Products" in res.actual
    assert res.url.endswith("inventory.html") and res.error
    assert resolve_data_path(res.screenshot).exists()


def test_wrong_url_assertion_fails(demo_url):
    res = result(run(demo_url, [T("TC-003", LOGIN + [{"action": "assert_url", "value": "/checkout"}])]), "TC-003")
    assert res.status == FAIL and "URL was" in res.actual


def test_missing_element_in_action_is_error_not_fail(demo_url):
    t = T("TC-004", [{"action": "navigate", "value": ""}, {"action": "click", "target": "button=Does Not Exist"},
                     {"action": "assert_visible", "target": "css=h1"}])
    res = result(run(demo_url, [t], timeout_ms=1000), "TC-004")
    assert res.status == ERROR and res.failed_step_index == 2 and "No element found" in res.error


def test_assert_visible_on_missing_element_is_fail(demo_url):
    t = T("TC-005", [{"action": "navigate", "value": ""}, {"action": "assert_visible", "target": "css=#nope"}])
    assert result(run(demo_url, [t], timeout_ms=800), "TC-005").status == FAIL


def test_unreachable_site_is_error_with_screenshot_attempt(data_dir):
    t = T("TC-006", [{"action": "navigate", "value": ""}, {"action": "assert_visible", "target": "css=h1"}])
    res = result(ExecutionRunner(RunConfig(website_url="http://127.0.0.1:9/", timeout_ms=1500)).run([t]), "TC-006")
    assert res.status == ERROR and ("ERR_CONNECTION_REFUSED" in res.error or "goto" in res.error)


def test_timeout_on_slow_action_is_error(demo_url):
    t = T("TC-007", [{"action": "navigate", "value": ""}, {"action": "click", "target": "css=#hidden-never", "timeout_ms": 300},
                     {"action": "assert_visible", "target": "css=h1"}])
    assert result(run(demo_url, [t]), "TC-007").status == ERROR


def test_blocked_variants_are_not_executed(demo_url):
    ok = [{"action": "navigate", "value": ""}, {"action": "assert_visible", "target": "css=h1"}]
    destructive = LOGIN + [{"action": "click", "target": "button=Delete account", "destructive": True},
                           {"action": "assert_text", "value": "Account deleted"}]
    tests = [T("B-1", ok, translation_status="BLOCKED", notes=["Step 2 cannot be translated"]),
             T("B-2", ok, translation_status="REVIEW", approved=False, notes=["check precondition"]),
             T("B-3", destructive),
             T("B-4", [{"action": "navigate", "value": "http://evil.example/x"}, {"action": "assert_visible", "target": "css=h1"}]),
             T("B-5", [{"action": "teleport"}]),
             T("OK", ok, translation_status="REVIEW", approved=True)]
    r = run(demo_url, tests)
    for tc_id in ("B-1", "B-2", "B-3", "B-4", "B-5"):
        res = result(r, tc_id)
        assert res.status == BLOCKED and res.blocked_reason and res.steps_log == [], tc_id
    assert "manual review" in result(r, "B-2").blocked_reason
    assert "authorisation" in result(r, "B-3").blocked_reason
    assert "allowed domains" in result(r, "B-4").blocked_reason
    assert result(r, "OK").status == PASS


def test_destructive_step_runs_only_with_explicit_authorisation(demo_url):
    t = T("TC-D", LOGIN + [{"action": "click", "target": "button=Delete account", "destructive": True},
                           {"action": "assert_text", "value": "Account deleted"}])
    assert result(run(demo_url, [t]), "TC-D").status == BLOCKED
    assert result(run(demo_url, [t], allow_destructive=True), "TC-D").status == PASS


def test_select_dropdown_and_text_assertion_with_equals(demo_url):
    t = T("TC-S", LOGIN + [{"action": "select", "target": "css=[data-test=product-sort-container]", "value": "Price (low to high)"},
                           {"action": "assert_text", "target": "css=#sort-state", "value": "Sorted by: Price (low to high)", "match": "equals"}])
    assert result(run(demo_url, [t]), "TC-S").status == PASS


def test_link_navigation_between_pages_and_wait_for(demo_url):
    t = T("TC-N", LOGIN + [{"action": "click", "target": "link=About"}, {"action": "assert_url", "value": "about.html"},
                           {"action": "wait_for", "target": "css=h1", "state": "visible"},
                           {"action": "assert_text", "value": "About Demo Shop"},
                           {"action": "click", "target": "link=Back to products"}, {"action": "assert_url", "value": r"inventory\.html$", "match": "regex"}])
    assert result(run(demo_url, [t]), "TC-N").status == PASS


def test_not_visible_assertion_and_form_error_flow(demo_url):
    t = T("TC-E", [{"action": "navigate", "value": ""}, {"action": "assert_not_visible", "target": "css=[data-test=error]"},
                   {"action": "click", "target": "submit=form"},
                   {"action": "assert_text", "target": "css=[data-test=error]", "value": "Epic sadface: Username is required"}])
    assert result(run(demo_url, [t]), "TC-E").status == PASS


def test_secrets_come_from_env_and_are_masked(demo_url, monkeypatch):
    monkeypatch.setenv("DEMO_USER", "standard_user")
    monkeypatch.setenv("DEMO_PASSWORD", "secret_sauce")
    t = T("TC-X", [{"action": "navigate", "value": ""}, {"action": "fill", "target": "field=username", "value": "{{env:DEMO_USER}}"},
                   {"action": "fill", "target": "field=password", "value": "{{env:DEMO_PASSWORD}}", "description": "Enter password"},
                   {"action": "click", "target": "button=Login"}, {"action": "assert_url", "value": "inventory.html"}])
    r = run(demo_url, [t])
    res = result(r, "TC-X")
    assert res.status == PASS
    logged = str(res.steps_log) + str(r.config)
    assert "secret_sauce" not in logged and "***" in logged
    monkeypatch.delenv("DEMO_PASSWORD")
    assert result(run(demo_url, [t]), "TC-X").status == ERROR


def test_ambiguous_target_is_reported_not_guessed(demo_url):
    t = T("TC-A", LOGIN + [{"action": "click", "target": "css=li"}, {"action": "assert_url", "value": "inventory.html"}])
    res = result(run(demo_url, [t], timeout_ms=1000), "TC-A")  # two <li> match: must not click "the first one"
    assert res.status == ERROR and "strict mode" in res.error.lower()


def test_console_errors_are_recorded(demo_url, data_dir):
    t = T("TC-C", [{"action": "navigate", "value": "missing-page.html"}, {"action": "assert_visible", "target": "css=h1"}])
    res = result(run(demo_url, [t]), "TC-C")
    assert res.status == ERROR and "HTTP 404" in res.error


def test_run_through_subprocess(demo_url):
    t = T("TC-P", LOGIN + [{"action": "assert_url", "value": "inventory.html"}])
    cfg = RunConfig(website_url=demo_url, timeout_ms=3000)
    seen = []
    r = run_in_subprocess(cfg, [t, T("TC-Q", [{"action": "navigate", "value": ""}], translation_status="BLOCKED")],
                          progress=lambda d, n, tc, st: seen.append((d, n, tc, st)))
    assert [x.status for x in r.results] == [PASS, BLOCKED]
    assert seen[-1][0] == 2 and seen[-1][1] == 2


def test_invalid_config_is_rejected():
    with pytest.raises(ValueError):
        ExecutionRunner(RunConfig(website_url="ftp://x"))
    with pytest.raises(ValueError):
        ExecutionRunner(RunConfig(website_url="http://x", browser="ie6"))
