"""Validation of LLM-generated test cases.

``validate_test_cases`` keeps the original behaviour (raises ValueError).
``build_report`` is the richer variant: it collects *all* problems instead of
stopping at the first one, so the UI can show them to the tester.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from jsonschema import Draft202012Validator

from .schema import TEST_CASE_SCHEMA

_SCHEMA_VALIDATOR = Draft202012Validator(TEST_CASE_SCHEMA)


@dataclass
class ValidationReport:
    test_cases: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    duplicate_ids: list[str] = field(default_factory=list)
    invalid_references: list[str] = field(default_factory=list)
    missing_criteria: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    coverage: dict[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors and not self.missing_criteria

    def summary(self) -> str:
        parts = list(self.errors)
        if self.missing_criteria:
            parts.append(
                "No test case covers these acceptance criteria: "
                + ", ".join(self.missing_criteria)
            )
        return "; ".join(parts) if parts else "OK"


def validate_feature(feature: object) -> list[str]:
    """Check that a requirement/feature has the shape the generator needs."""
    if not isinstance(feature, dict):
        return ["A feature must be a JSON object."]
    errors = []
    if not isinstance(feature.get("id"), str) or not feature["id"].strip():
        errors.append("Feature needs a non-empty string 'id' (e.g. 'US-01').")
    criteria = feature.get("acceptance_criteria")
    if not isinstance(criteria, list) or not criteria:
        errors.append("Feature needs a non-empty 'acceptance_criteria' list.")
        return errors
    seen = set()
    for i, criterion in enumerate(criteria, 1):
        if not isinstance(criterion, dict) or not isinstance(criterion.get("id"), str):
            errors.append(f"Acceptance criterion #{i} needs a string 'id'.")
            continue
        if criterion["id"] in seen:
            errors.append(f"Duplicate acceptance criterion id: {criterion['id']}")
        seen.add(criterion["id"])
    return errors


def parse_llm_json(raw: str) -> list:
    """Parse an LLM answer into a list of test cases.

    Tolerates <think> blocks, Markdown fences and a wrapper object such as
    {"test_cases": [...]} (Ollama's format=json often returns an object).
    """
    text = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.S).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as first_error:
        start, end = text.find("["), text.rfind("]")
        if start == -1 or end <= start:
            raise ValueError(f"Invalid JSON response: {first_error}")
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            raise ValueError(f"Invalid JSON response: {first_error}")

    if isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list) and value and all(isinstance(v, dict) for v in value):
                return value
        if "id" in data and "steps" in data:
            return [data]
    if not isinstance(data, list):
        raise ValueError("The response must be a JSON array.")
    return data


def build_report(response: str, feature: dict) -> ValidationReport:
    """Validate a raw LLM response against the schema and the feature."""
    feature_errors = validate_feature(feature)
    if feature_errors:
        raise ValueError("; ".join(feature_errors))

    candidates = parse_llm_json(response)
    if not candidates:
        raise ValueError("No test cases were generated.")

    valid_criteria = [c["id"] for c in feature["acceptance_criteria"]]
    report = ValidationReport()
    seen_ids: set[str] = set()

    for index, test_case in enumerate(candidates, 1):
        label = test_case.get("id", f"#{index}") if isinstance(test_case, dict) else f"#{index}"
        schema_errors = sorted(_SCHEMA_VALIDATOR.iter_errors(test_case), key=lambda e: list(e.path))
        if schema_errors:
            report.errors.append(
                f"Invalid test case at position {index} ({label}): {schema_errors[0].message}"
            )
            continue
        if test_case["id"] in seen_ids:
            report.duplicate_ids.append(test_case["id"])
            report.errors.append(f"Duplicate test case ID: {test_case['id']}")
            continue
        seen_ids.add(test_case["id"])

        bad_ref = False
        if test_case["user_story"] != feature["id"]:
            report.invalid_references.append(f"{test_case['id']}: user_story '{test_case['user_story']}'")
            report.errors.append(f"{test_case['id']} has an incorrect user_story ID.")
            bad_ref = True
        if test_case["acceptance_criterion"] not in valid_criteria:
            report.invalid_references.append(
                f"{test_case['id']}: acceptance_criterion '{test_case['acceptance_criterion']}'"
            )
            report.errors.append(f"{test_case['id']} references an unknown acceptance criterion.")
            bad_ref = True
        if not bad_ref:
            report.test_cases.append(test_case)

    report.coverage = {ac: 0 for ac in valid_criteria}
    for test_case in report.test_cases:
        report.coverage[test_case["acceptance_criterion"]] += 1
    report.missing_criteria = [ac for ac, n in report.coverage.items() if n == 0]

    if report.test_cases and not any(t["type"] == "negative" for t in report.test_cases):
        report.warnings.append("No negative test cases were generated.")
    return report


def find_missing_coverage(test_cases: list[dict], feature: dict) -> list[str]:
    covered = {t.get("acceptance_criterion") for t in test_cases}
    return [c["id"] for c in feature["acceptance_criteria"] if c["id"] not in covered]


def validate_test_cases(response: str, feature: dict) -> list[dict]:
    """Original strict API: return the test cases or raise ValueError."""
    report = build_report(response, feature)
    if not report.ok:
        raise ValueError(report.summary())
    return report.test_cases
