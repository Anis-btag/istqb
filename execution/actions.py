"""Structured, executable test-step format.

Natural-language steps are *never* executed directly. They must first be
translated into the actions below (see translator.py) or written by hand.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

ALLOWED_ACTIONS = (
    "navigate", "click", "fill", "select",
    "assert_visible", "assert_not_visible", "assert_text", "assert_url", "wait_for",
)
TARGET_REQUIRED = {"click", "fill", "select", "assert_visible", "assert_not_visible"}
VALUE_REQUIRED = {"navigate", "fill", "select", "assert_text", "assert_url"}
MATCH_MODES = ("contains", "equals", "regex")
WAIT_STATES = ("visible", "hidden", "attached", "detached")
TARGET_KINDS = (
    "css", "xpath", "text", "label", "placeholder", "testid", "id",
    "role", "button", "link", "field", "submit",
)
ENV_PLACEHOLDER = re.compile(r"\{\{env:([A-Za-z_][A-Za-z0-9_]*)\}\}")


@dataclass
class Action:
    action: str
    target: str | None = None
    value: str | None = None
    description: str = ""
    match: str = "contains"
    state: str = "visible"
    timeout_ms: int | None = None
    destructive: bool = False
    step_ref: int | None = None  # index of the natural-language step it came from

    def to_dict(self) -> dict:
        return asdict(self)


def validate_action(data: object) -> list[str]:
    """Return a list of problems (empty list = valid)."""
    if not isinstance(data, dict):
        return ["Action must be an object."]
    errors = []
    name = data.get("action")
    if name not in ALLOWED_ACTIONS:
        return [f"Unknown action '{name}'. Allowed: {', '.join(ALLOWED_ACTIONS)}."]
    target, value = data.get("target"), data.get("value")
    if name in TARGET_REQUIRED and not (isinstance(target, str) and target.strip()):
        errors.append(f"'{name}' needs a target.")
    if isinstance(target, str) and target.strip():
        kind, sep, _ = target.partition("=")
        if sep and kind in TARGET_KINDS:
            pass
        elif not sep or kind not in TARGET_KINDS:
            errors.append(
                f"Target '{target}' must start with one of: "
                + ", ".join(k + "=" for k in TARGET_KINDS)
            )
    if name in VALUE_REQUIRED and not isinstance(value, str):
        errors.append(f"'{name}' needs a string value (may be empty for fill/navigate).")
    if name in ("assert_text", "assert_url") and isinstance(value, str) and value == "":
        errors.append(f"'{name}' needs a non-empty value.")
    if name == "wait_for" and not target:
        try:
            ms = int(value)
            if not 0 < ms <= 10000:
                errors.append("wait_for with only a value needs milliseconds between 1 and 10000.")
        except (TypeError, ValueError):
            errors.append("wait_for needs a target or a numeric millisecond value.")
    if data.get("match", "contains") not in MATCH_MODES:
        errors.append(f"match must be one of {MATCH_MODES}.")
    if data.get("state", "visible") not in WAIT_STATES:
        errors.append(f"state must be one of {WAIT_STATES}.")
    if data.get("match") == "regex" and isinstance(value, str):
        try:
            re.compile(value)
        except re.error as exc:
            errors.append(f"Invalid regular expression: {exc}")
    return errors


def validate_actions(actions: object) -> list[str]:
    if not isinstance(actions, list) or not actions:
        return ["Executable steps must be a non-empty list."]
    errors = []
    for i, item in enumerate(actions, 1):
        errors += [f"Action {i}: {e}" for e in validate_action(item)]
    if not any(isinstance(a, dict) and str(a.get("action", "")).startswith("assert") for a in actions):
        errors.append("The test has no assertion (assert_*), so it could never fail. Add one.")
    return errors


def env_placeholders(text: str | None) -> list[str]:
    return ENV_PLACEHOLDER.findall(text or "")
