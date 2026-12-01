import logging
import os
from dataclasses import dataclass

from .llm_client import ask_llm
from .prompts import SYSTEM_PROMPT, build_prompt
from .validator import ValidationReport, build_report, validate_feature

logger = logging.getLogger(__name__)


@dataclass
class GenerationResult:
    test_cases: list[dict]
    report: ValidationReport
    attempts: int


def generate_with_report(feature: dict, max_attempts: int | None = None) -> GenerationResult:
    """Generate test cases; retry with validator feedback if the result is invalid.

    Returns the best attempt together with its ValidationReport so the caller
    can show remaining problems (e.g. uncovered acceptance criteria).
    """
    problems = validate_feature(feature)
    if problems:
        raise ValueError("; ".join(problems))

    max_attempts = max_attempts or int(os.getenv("GENERATION_MAX_ATTEMPTS", "2"))
    feedback = None
    best: ValidationReport | None = None
    last_error = "unknown error"
    attempts = 0

    for attempts in range(1, max_attempts + 1):
        response = ask_llm(system=SYSTEM_PROMPT, prompt=build_prompt(feature, feedback))
        try:
            report = build_report(response, feature)
        except ValueError as exc:
            last_error = str(exc)
            logger.warning("Attempt %d unusable: %s", attempts, last_error)
            feedback = last_error
            continue

        score = (len(report.test_cases) - len(report.missing_criteria) * 5, -len(report.errors))
        if best is None or score > (len(best.test_cases) - len(best.missing_criteria) * 5, -len(best.errors)):
            best = report
        if report.ok:
            break
        logger.warning("Attempt %d has problems: %s", attempts, report.summary())
        feedback = report.summary()

    if best is None:
        raise ValueError(f"Test case generation failed: {last_error}")
    return GenerationResult(best.test_cases, best, attempts)


def generate_test_cases(feature: dict) -> list[dict]:
    """Original API: returns only fully valid, fully covering test cases."""
    result = generate_with_report(feature)
    if not result.report.ok:
        raise ValueError(result.report.summary())
    return result.test_cases
