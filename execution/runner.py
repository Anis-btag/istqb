"""Playwright test runner.

Status rules
  PASS     all steps ran and all assertions held
  FAIL     an assertion did not hold (the application behaved differently than expected)
  ERROR    a step could not be performed (element missing/ambiguous, timeout, navigation or browser error)
  BLOCKED  not executed: untranslatable/unapproved test, destructive step without authorisation,
           navigation outside the allowed domains
"""
from __future__ import annotations

import logging
import os
import platform
import re
import shlex
import time
from dataclasses import dataclass, field
from datetime import datetime
from importlib import metadata
from pathlib import Path
from typing import Callable
from urllib.parse import urljoin, urlparse

from config import get_data_dir, screenshots_dir

from .actions import ENV_PLACEHOLDER, Action, validate_actions
from .locators import LocatorError, LocatorNotFound, resolve_locator
from .models import BLOCKED, ERROR, FAIL, PASS, CaseResult, ExecutableTest, RunResult

logger = logging.getLogger(__name__)

SCREENSHOT_MODES = ("failures", "every_test", "every_step", "none")
BROWSERS = ("chromium", "firefox", "webkit")


@dataclass
class RunConfig:
    website_url: str
    project_name: str = "ISTQB Project"
    browser: str = "chromium"
    headless: bool = True
    timeout_ms: int = 10000
    slow_mo_ms: int = 0
    viewport_width: int = 1280
    viewport_height: int = 720
    screenshots: str = "failures"
    allow_destructive: bool = False
    allowed_domains: list[str] = field(default_factory=list)
    http_auth_user_env: str = ""       # NAMES of env vars, never the secrets themselves
    http_auth_pass_env: str = ""
    storage_state_path: str = ""       # Playwright storage state (saved login session)
    executable_path: str = field(default_factory=lambda: os.getenv("BROWSER_EXECUTABLE_PATH", ""))
    channel: str = field(default_factory=lambda: os.getenv("BROWSER_CHANNEL", ""))
    launch_args: list[str] = field(default_factory=lambda: shlex.split(os.getenv("BROWSER_ARGS", "")))
    run_id: str = ""

    def public_dict(self) -> dict:
        """Config safe to persist (no secrets exist in it, only env var names)."""
        return {k: v for k, v in self.__dict__.items() if k not in ("launch_args",)}


class AssertionFailure(Exception):
    def __init__(self, expected: str, actual: str):
        super().__init__(f"Expected {expected}; actual: {actual}")
        self.expected, self.actual = expected, actual


class ActionError(Exception):
    pass


def _short(text: str, n: int = 400) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def _first_line(exc: Exception) -> str:
    return _short(str(exc).strip().splitlines()[0] if str(exc).strip() else exc.__class__.__name__, 600)


def _mask(action: Action) -> str | None:
    sensitive = re.search(r"password|passwd|secret|token|api.?key", f"{action.target} {action.description}", re.I)
    if action.action == "fill" and (sensitive or ENV_PLACEHOLDER.search(action.value or "")):
        return "***"
    return action.value


def _resolve_env(value: str) -> str:
    def repl(m):
        name = m.group(1)
        if name not in os.environ:
            raise ActionError(f"Environment variable '{name}' is not set (see .env.example).")
        return os.environ[name]
    return ENV_PLACEHOLDER.sub(repl, value)


class ExecutionRunner:
    def __init__(self, config: RunConfig):
        if config.browser not in BROWSERS:
            raise ValueError(f"Unsupported browser '{config.browser}'.")
        if config.screenshots not in SCREENSHOT_MODES:
            raise ValueError(f"screenshots must be one of {SCREENSHOT_MODES}.")
        if not urlparse(config.website_url).scheme in ("http", "https"):
            raise ValueError("website_url must start with http:// or https://")
        self.cfg = config
        self.run_id = config.run_id or f"RUN-{datetime.now():%Y%m%d-%H%M%S}"
        self.allowed = {urlparse(config.website_url).hostname, *config.allowed_domains} - {None}
        self.shot_dir = screenshots_dir() / self.run_id
        self.shot_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ pre-checks
    def _precheck(self, test: ExecutableTest) -> str | None:
        """Return a reason if the test must be BLOCKED, else None."""
        if test.translation_status == "BLOCKED":
            return "Test could not be translated into executable steps. " + " ".join(test.notes)
        if test.translation_status == "REVIEW" and not test.approved:
            return "Requires manual review before it can run. " + " ".join(test.notes)
        problems = validate_actions(test.actions)
        if problems:
            return "Invalid executable steps: " + " ".join(problems)
        if not self.cfg.allow_destructive:
            risky = [a for a in test.actions if a.get("destructive")]
            if risky:
                return (f"Contains potentially destructive/state-changing step(s) "
                        f"({_short(risky[0].get('description', ''), 80)}). Not executed without explicit authorisation.")
        for a in test.actions:
            if a["action"] == "navigate" and urlparse(a["value"]).hostname not in (None, *self.allowed):
                return f"Navigation to '{a['value']}' is outside the allowed domains: {sorted(self.allowed)}."
        return None

    # ------------------------------------------------------------------ run
    def run(self, tests: list[ExecutableTest], progress: Callable[[int, int, str, str], None] | None = None) -> RunResult:
        started = time.perf_counter()
        run = RunResult(run_id=self.run_id, project_name=self.cfg.project_name, website_url=self.cfg.website_url,
                        started_at=datetime.now().isoformat(timespec="seconds"), browser=self.cfg.browser,
                        config=self.cfg.public_dict())
        runnable = []
        results: dict[str, CaseResult] = {}
        for t in tests:
            reason = self._precheck(t)
            if reason:
                results[t.tc_id] = CaseResult(t.tc_id, BLOCKED, blocked_reason=reason,
                                              started_at=datetime.now().isoformat(timespec="seconds"),
                                              expected=t.expected_result)
            else:
                runnable.append(t)

        done = 0

        def report(tc_id: str, status: str):
            nonlocal done
            done += 1
            if progress:
                progress(done, len(tests), tc_id, status)

        for tc_id, r in results.items():
            report(tc_id, r.status)

        if runnable:
            try:
                from playwright.sync_api import sync_playwright
            except ImportError as exc:  # pragma: no cover
                raise RuntimeError("Playwright is not installed. Run: pip install -r requirements.txt") from exc
            with sync_playwright() as pw:
                browser = None
                for t in runnable:
                    try:
                        if browser is None or not browser.is_connected():
                            browser = self._launch(pw)
                            if not run.environment:
                                run.environment = self._environment(browser)
                        results[t.tc_id] = self._run_test(browser, t)
                    except Exception as exc:  # launch failure or browser crash
                        logger.exception("Test %s crashed the browser", t.tc_id)
                        hint = ""
                        if "Executable doesn't exist" in str(exc):
                            hint = f" Install browsers with: python -m playwright install {self.cfg.browser}"
                        results[t.tc_id] = CaseResult(
                            t.tc_id, ERROR, error=_first_line(exc) + hint, expected=t.expected_result,
                            started_at=datetime.now().isoformat(timespec="seconds"))
                        browser = None
                    report(t.tc_id, results[t.tc_id].status)
                if browser is not None and browser.is_connected():
                    browser.close()

        run.results = [results[t.tc_id] for t in tests]
        run.duration_s = round(time.perf_counter() - started, 2)
        run.finished_at = datetime.now().isoformat(timespec="seconds")
        run.environment = {**self._base_environment(), **run.environment}
        return run

    # ------------------------------------------------------------------ browser
    def _launch(self, pw):
        kwargs: dict = {"headless": self.cfg.headless, "slow_mo": self.cfg.slow_mo_ms}
        if self.cfg.executable_path:
            kwargs["executable_path"] = self.cfg.executable_path
        if self.cfg.channel:
            kwargs["channel"] = self.cfg.channel
        if self.cfg.launch_args:
            kwargs["args"] = self.cfg.launch_args
        return getattr(pw, self.cfg.browser).launch(**kwargs)

    def _base_environment(self) -> dict:
        try:
            pw_version = metadata.version("playwright")
        except metadata.PackageNotFoundError:  # pragma: no cover
            pw_version = "unknown"
        return {"os": platform.platform(), "python": platform.python_version(), "playwright": pw_version,
                "headless": self.cfg.headless, "viewport": f"{self.cfg.viewport_width}x{self.cfg.viewport_height}"}

    def _environment(self, browser) -> dict:
        env = {"browser": f"{self.cfg.browser} {browser.version}"}
        try:
            ctx = browser.new_context()
            env["user_agent"] = ctx.new_page().evaluate("navigator.userAgent")
            ctx.close()
        except Exception:  # not essential
            pass
        return env

    def _new_context(self, browser):
        kwargs: dict = {"viewport": {"width": self.cfg.viewport_width, "height": self.cfg.viewport_height}}
        user, pwd = os.getenv(self.cfg.http_auth_user_env or "_"), os.getenv(self.cfg.http_auth_pass_env or "_")
        if user and pwd:
            kwargs["http_credentials"] = {"username": user, "password": pwd}
        if self.cfg.storage_state_path and Path(self.cfg.storage_state_path).exists():
            kwargs["storage_state"] = self.cfg.storage_state_path
        return browser.new_context(**kwargs)

    # ------------------------------------------------------------------ one test
    def _screenshot(self, page, name: str) -> str:
        try:
            path = self.shot_dir / f"{name}.png"
            page.screenshot(path=str(path), full_page=True)
            return path.relative_to(get_data_dir()).as_posix()
        except Exception as exc:
            logger.warning("Screenshot failed: %s", exc)
            return ""

    def _run_test(self, browser, test: ExecutableTest) -> CaseResult:
        result = CaseResult(test.tc_id, PASS, started_at=datetime.now().isoformat(timespec="seconds"))
        t0 = time.perf_counter()
        ctx = self._new_context(browser)
        ctx.set_default_timeout(self.cfg.timeout_ms)
        page = ctx.new_page()
        console: list[str] = []
        page.on("console", lambda m: console.append(f"console.{m.type}: {_short(m.text, 300)}") if m.type == "error" else None)
        page.on("pageerror", lambda e: console.append(f"pageerror: {_short(str(e), 300)}"))
        page.on("response", lambda r: console.append(f"HTTP {r.status} {r.url}") if r.status >= 400 else None)

        try:
            for index, raw in enumerate(test.actions, 1):
                action = Action(**{k: raw.get(k) for k in Action.__dataclass_fields__ if k in raw})
                step0 = time.perf_counter()
                log = {"index": index, "action": action.action, "target": action.target, "value": _mask(action),
                       "description": action.description, "status": "passed", "error": "", "screenshot": ""}
                try:
                    self._execute(page, action)
                except AssertionFailure as exc:
                    log.update(status="failed", error=str(exc))
                    self._fail(result, FAIL, index, action, exc.expected, exc.actual, str(exc), page)
                except Exception as exc:
                    log.update(status="error", error=_first_line(exc))
                    self._fail(result, ERROR, index, action,
                               f"Step to complete: {action.description or action.action}", _first_line(exc),
                               _first_line(exc), page)
                log["duration_ms"] = int((time.perf_counter() - step0) * 1000)
                if self.cfg.screenshots == "every_step" and result.status == PASS:
                    log["screenshot"] = self._screenshot(page, f"{test.tc_id}_step{index}")
                result.steps_log.append(log)
                if result.status != PASS:
                    break
            if result.status == PASS and self.cfg.screenshots in ("every_test", "every_step"):
                result.screenshot = self._screenshot(page, f"{test.tc_id}_final")
            result.url = result.url or page.url
        except Exception as exc:  # browser/page died unexpectedly
            result.status, result.error = ERROR, _first_line(exc)
            result.actual = result.actual or result.error
        finally:
            result.console_log = console[:50]
            result.duration_s = round(time.perf_counter() - t0, 2)
            result.expected = result.expected or test.expected_result
            try:
                ctx.close()
            except Exception:
                pass
        return result

    def _fail(self, result: CaseResult, status: str, index: int, action: Action, expected: str,
              actual: str, error: str, page) -> None:
        result.status, result.failed_step_index = status, index
        result.failed_step = action.description or action.action
        result.expected, result.actual, result.error = expected, actual, error
        try:
            result.url = page.url
        except Exception:
            pass
        if self.cfg.screenshots != "none":
            result.screenshot = self._screenshot(page, f"{result.tc_id}_FAILED")

    # ------------------------------------------------------------------ actions
    def _url(self, value: str) -> str:
        url = urljoin(self.cfg.website_url, value) if value else self.cfg.website_url
        host = urlparse(url).hostname
        if host not in self.allowed:
            raise ActionError(f"Navigation to '{host}' is outside the allowed domains.")
        return url

    def _text(self, locator_or_page, target: str | None, timeout: int) -> str:
        if target is None:
            return locator_or_page.locator("body").inner_text(timeout=timeout)
        return locator_or_page.inner_text(timeout=timeout)

    def _execute(self, page, a: Action) -> None:
        timeout = a.timeout_ms or self.cfg.timeout_ms
        name = a.action

        if name == "navigate":
            response = page.goto(self._url(_resolve_env(a.value or "")), wait_until="domcontentloaded", timeout=timeout)
            if response is not None and response.status >= 400:
                raise ActionError(f"Navigation returned HTTP {response.status}.")
            return

        if name == "wait_for" and not a.target:
            page.wait_for_timeout(int(a.value))
            return

        is_assert = name.startswith("assert") or name == "wait_for"
        if name == "assert_url":
            return self._assert_url(page, a, timeout)
        if name == "assert_text" and not a.target:
            return self._assert_text(page.locator("body"), a, timeout, "page")

        try:
            locator = resolve_locator(page, a.target, timeout)
        except LocatorNotFound as exc:
            if name == "assert_not_visible":
                return
            if is_assert:
                raise AssertionFailure(f"element '{a.target}' to be present", str(exc)) from exc
            raise ActionError(str(exc)) from exc
        except LocatorError as exc:
            raise ActionError(str(exc)) from exc

        if name == "click":
            locator.click(timeout=timeout)
        elif name == "fill":
            locator.fill(_resolve_env(a.value or ""), timeout=timeout)
        elif name == "select":
            value = _resolve_env(a.value or "")
            try:
                locator.select_option(label=value, timeout=min(timeout, 2000))
            except Exception:
                locator.select_option(value=value, timeout=timeout)
        elif name == "assert_visible":
            try:
                locator.first.wait_for(state="visible", timeout=timeout)
            except Exception:
                raise AssertionFailure(f"element '{a.target}' to be visible", "element is not visible")
        elif name == "assert_not_visible":
            try:
                locator.first.wait_for(state="hidden", timeout=timeout)
            except Exception:
                raise AssertionFailure(f"element '{a.target}' to be hidden", "element is visible")
        elif name == "assert_text":
            self._assert_text(locator.first, a, timeout, f"element '{a.target}'")
        elif name == "wait_for":
            locator.first.wait_for(state=a.state, timeout=timeout)

    def _assert_text(self, locator, a: Action, timeout: int, where: str) -> None:
        expected = " ".join(_resolve_env(a.value or "").split())
        deadline = time.monotonic() + timeout / 1000
        actual = ""
        while True:
            try:
                actual = " ".join(locator.inner_text(timeout=500).split())
            except Exception:
                actual = ""
            ok = (expected == actual) if a.match == "equals" else (
                re.search(expected, actual) is not None if a.match == "regex" else expected in actual)
            if ok:
                return
            if time.monotonic() >= deadline:
                break
            time.sleep(0.1)
        raise AssertionFailure(f"{where} text {a.match} '{expected}'", f"text was '{_short(actual, 250)}'")

    def _assert_url(self, page, a: Action, timeout: int) -> None:
        expected = a.value or ""
        deadline = time.monotonic() + timeout / 1000
        while True:
            url = page.url
            ok = (url == expected) if a.match == "equals" else (
                re.search(expected, url) is not None if a.match == "regex" else expected in url)
            if ok:
                return
            if time.monotonic() >= deadline:
                raise AssertionFailure(f"URL {a.match} '{expected}'", f"URL was '{url}'")
            time.sleep(0.1)
