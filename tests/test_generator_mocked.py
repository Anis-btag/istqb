"""Generation pipeline with a fake LLM (deterministic). Live-LLM tests are in test_ollama_live.py."""
import json

import pytest

from generator import generator as gen
from tests.conftest import make_tc


def fake_llm(responses, prompts):
    it = iter(responses)

    def ask(system, prompt):
        prompts.append(prompt)
        return next(it)
    return ask


def test_first_attempt_ok(monkeypatch, feature):
    prompts = []
    monkeypatch.setattr(gen, "ask_llm", fake_llm([json.dumps([make_tc(1, "AC-01-1"), make_tc(2, "AC-01-2", type="negative")])], prompts))
    result = gen.generate_with_report(feature)
    assert result.attempts == 1 and result.report.ok and len(result.test_cases) == 2


def test_retry_gets_validator_feedback(monkeypatch, feature):
    prompts = []
    good = json.dumps([make_tc(1, "AC-01-1"), make_tc(2, "AC-01-2", type="negative")])
    monkeypatch.setattr(gen, "ask_llm", fake_llm([json.dumps([make_tc(1, "AC-01-1")]), good], prompts))
    result = gen.generate_with_report(feature)
    assert result.attempts == 2 and result.report.ok
    assert "AC-01-2" in prompts[1] and "PREVIOUS ANSWER HAD PROBLEMS" in prompts[1]


def test_incomplete_result_is_returned_with_report_but_strict_api_raises(monkeypatch, feature):
    partial = json.dumps([make_tc(1, "AC-01-1")])
    monkeypatch.setattr(gen, "ask_llm", fake_llm([partial, partial, partial, partial], []))
    result = gen.generate_with_report(feature)
    assert not result.report.ok and result.report.missing_criteria == ["AC-01-2"]
    with pytest.raises(ValueError, match="AC-01-2"):
        gen.generate_test_cases(feature)


def test_garbage_twice_raises(monkeypatch, feature):
    monkeypatch.setattr(gen, "ask_llm", fake_llm(["nonsense", "still nonsense"], []))
    with pytest.raises(ValueError, match="generation failed"):
        gen.generate_with_report(feature)


def test_invalid_feature_is_rejected_before_calling_llm(monkeypatch):
    monkeypatch.setattr(gen, "ask_llm", lambda *a, **k: pytest.fail("LLM must not be called"))
    with pytest.raises(ValueError):
        gen.generate_with_report({"id": "US-1"})
